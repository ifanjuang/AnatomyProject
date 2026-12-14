"""Compare two Direct GS stills through the same source camera and photo crops."""

import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy.special import expit

from camera_contract import resize_crop
from dataset_transaction import staged_dataset
from direct_anatomy_render import render_views
from inspect_uv0 import raster_shape, verify_seals
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from photo_uv import photo_camera
from ply_audit import audit, columns, read_vertices
from refine_direct import rgb_from_sh
from render_metrics import measure


def load_still(job, sampling, seals):
    paths = [job / name for name in ('animation.json', 'metric_local.json', 'cache/complete.json')]
    seals.update({path: digest(path) for path in paths})
    animation, metric, cache = [json.loads(path.read_text(encoding='utf-8')) for path in paths]
    if (animation.get('kind'), animation.get('quality'), animation.get('sampling')) != ('image', 'direct', sampling):
        raise ValueError(f'expected Direct GS still with {sampling} sampling')
    row, = metric['views']
    frame, = animation['frames']
    name = frame['name']
    if not re.fullmatch(r'[0-9]+', name) or row['source_frame'] != frame['frame']:
        raise ValueError('inconsistent frame identity')
    ply = job / 'PLY' / f'{name}.ply'
    grid = raster_shape(row['processed_hw'])
    native = raster_shape(row['native_hw'])
    photo = job / 'cache' / (f'{name}.native.png' if native != grid else f'{name}.png')
    inputs = dict(ply=ply, image=job / 'cache' / f'{name}.png', depth=job / 'metric_artifacts' / f'{name}.npy')
    for key, path in inputs.items():
        if (job / row[key]).resolve() != path.resolve() or not path.resolve().is_relative_to(job):
            raise ValueError(f'unexpected {key} path')
        seals[path] = row['sha256'][key]
    if not photo.resolve().is_relative_to(job) or cache[inputs['image'].name] != seals[inputs['image']]:
        raise ValueError('inconsistent photo cache')
    seals[photo] = cache[photo.name]
    return row, ply, photo


def load_gaussians(path):
    check = audit(path, mmap=False)
    if check['status'] != 'passed' or check['nonpositive_z'] or any(k.startswith('f_rest_') for k in check['fields']):
        raise ValueError('invalid degree-zero Direct GS PLY')
    v, _ = read_vertices(path, mmap=False)
    return dict(means=columns(v, ('x', 'y', 'z')),
                quats=columns(v, [f'rot_{i}' for i in range(4)]),
                scales=np.exp(columns(v, [f'scale_{i}' for i in range(3)])),
                opacities=expit(v['opacity']), srgb=rgb_from_sh(columns(v, ['f_dc_0', 'f_dc_1', 'f_dc_2'])))


def crop_box(width, height, u, v, size):
    if not 0 <= u <= 1 or not 0 <= v <= 1 or not 8 <= size <= min(1024, width, height):
        raise ValueError('crop center must be normalized and crop size must fit the native photo')
    x = min(max(round(u * width - size / 2), 0), width - size)
    y = min(max(round(v * height - size / 2), 0), height - size)
    return x, y, x + size, y + size


def run(surface, native, observations_dir, output, regions, *, size=448, backend=None):
    surface, native, observed = (Path(p).resolve(strict=True) for p in (surface, native, observations_dir))
    output = Path(output).absolute()
    if any(output.resolve().is_relative_to(p) for p in (surface, native, observed, Path(__file__).resolve().parents[2])):
        raise ValueError('output must be outside source directories and repository')
    seals = {}
    a, ply_a, photo_path = load_still(surface, 'surface', seals)
    b, ply_b, photo_b = load_still(native, 'surface-native', seals)
    if (any(a[key] != b[key] for key in ('processed_hw', 'native_hw', 'intrinsics'))
            or any(a['sha256'][key] != b['sha256'][key] for key in ('image', 'depth'))
            or seals[photo_path] != seals[photo_b]):
        raise ValueError('the PLY pair must share the sealed camera, photo and depth')
    uv_report = observed / 'report.json'
    seals[uv_report] = digest(uv_report)
    uv = json.loads(uv_report.read_text(encoding='utf-8'))
    if (uv.get('schema') != 'sharp2.direct_uv0_observations/1' or uv['ply_sha256'] != seals[ply_a]
            or uv['native_rgb_sha256'] != seals[photo_path] or uv['observations'] != 'observations.npz'):
        raise ValueError('UV0 observations do not match the reference surface')
    samples = observed / 'observations.npz'
    seals[samples] = uv['observations_sha256']
    verify_seals(seals)

    with Image.open(photo_path) as image:
        photo = image.convert('RGB')
    h, w = raster_shape(a['native_hw'])
    if photo.size != (w, h):
        raise ValueError('native photo dimensions differ')
    if not regions or len(regions) > 8 or len({name for name, *_ in regions}) != len(regions):
        raise ValueError('provide one to eight distinct regions')
    boxes = {name: crop_box(w, h, x, y, size) for name, x, y in regions}
    K, _ = photo_camera(a['intrinsics'], a['processed_hw'], (h, w))
    points = [load_gaussians(path) for path in (ply_a, ply_b)]
    report = dict(schema='sharp2.direct_photo_comparison/1', status='diagnostic_complete',
                  native_hw=[h, w], geometry_published=False, independent_view_validated=False,
                  metrics_mask='reference alpha >= .95, same for both renders', regions={},
                  input_sha256={str(path): sha for path, sha in seals.items()})
    with staged_dataset(output) as stage, TemporaryDirectory() as tmp:
        stage.mkdir()
        tile = min(size, 384)
        details = Image.new('RGB', (3 * tile, len(boxes) * (tile + 26)), '#181818')
        labels = ImageDraw.Draw(details)
        for i, (name, box) in enumerate(boxes.items()):
            K_crop = resize_crop(K, 1., 1., *box[:2])
            target = photo.crop(box)
            images, alpha = [], []
            for index, data in enumerate(points):
                folder = Path(tmp) / f'{i}-{index}'
                folder.mkdir()
                render_views(data, K_crop, (size, size), folder, max_pixels=size * size,
                             pivot_z=1., angles=(0,), backend=backend)
                with Image.open(folder / 'yaw_+00_rgb.png') as image:
                    images.append(image.convert('RGB'))
                with Image.open(folder / 'yaw_+00_alpha.png') as image:
                    alpha.append(np.array(image, dtype=np.float32) / 255)
            mask = alpha[0] >= .95
            target_rgb = np.asarray(target, dtype=np.float32) / 255
            metrics = [measure(np.asarray(img, dtype=np.float32) / 255, al, target_rgb, mask)
                       if mask.any() else None for img, al in zip(images, alpha)]
            report['regions'][name] = dict(box_xyxy=list(box), K=K_crop.tolist(), pixels=int(mask.sum()),
                                           surface=metrics[0], surface_native=metrics[1])
            top = i * (tile + 26)
            for index, (label, image) in enumerate(zip(('Photo', 'Surface', 'Surface native'), [target, *images])):
                left = index * tile
                labels.text((left + 6, top + 6), f'{name} | {label}', fill='white')
                details.paste(image.resize((tile, tile), Image.Resampling.LANCZOS), (left, top + 26))
        details.save(stage / 'details.png')

        with np.load(samples, allow_pickle=False) as data:
            coords = data['uv']
        ph, pw = raster_shape(a['processed_hw'])
        coverage = np.zeros((ph, pw), np.uint8)
        coverage[coords[:, 1], coords[:, 0]] = 255
        photo.thumbnail((800, 900), Image.Resampling.LANCZOS)
        sw, sh = photo.size
        sheet = Image.new('RGB', (2 * sw, sh + 26), '#181818')
        sheet.paste(photo, (0, 26))
        sheet.paste(Image.fromarray(coverage).resize(photo.size, Image.Resampling.BOX).convert('RGB'), (sw, 26))
        draw = ImageDraw.Draw(sheet)
        draw.text((6, 6), 'UV0 | Photo source', fill='white')
        draw.text((sw + 6, 6), 'UV0 | Pixels echantillonnes', fill='white')
        for name, (x0, y0, x1, y1) in boxes.items():
            box = (x0 * sw / w, 26 + y0 * sh / h, x1 * sw / w, 26 + y1 * sh / h)
            draw.rectangle(box, outline='#ffcd4d', width=2)
            draw.text(box[:2], name, fill='#ffcd4d', stroke_width=2, stroke_fill='#181818')
        sheet.save(stage / 'uv0.png')
        verify_seals(seals)
        report['outputs'] = {name: digest(stage / name) for name in ('details.png', 'uv0.png')}
        atomic_manifest(stage / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--surface', required=True)
    parser.add_argument('--native', required=True)
    parser.add_argument('--uv0', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--region', nargs=3, action='append', required=True, metavar=('NAME', 'U', 'V'))
    parser.add_argument('--size', type=int, default=448)
    args = parser.parse_args()
    run(args.surface, args.native, args.uv0, args.output,
        [(name, float(u), float(v)) for name, u, v in args.region], size=args.size)
    print(Path(args.output) / 'details.png')

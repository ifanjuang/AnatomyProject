"""Full-frame GPU source-camera comparison of constant GS RGB and projected photo RGB."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.special import expit
import torch

from camera_contract import resize_crop
from compare_direct_photo import load_still
from dataset_transaction import staged_dataset
from enhanced_ply import to_linear, to_srgb
from inspect_uv0 import verify_seals
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from multisource_job import G
from perspective_audit import render
from photo_uv import strict_sample
from pilot_color_batch import verify_color_only
from ply_audit import columns, read_vertices
from raster_backend import RasterBackend
from refine_direct import rgb_from_sh


def texture_source_view(maps, reference_rgb, source_depth, source_valid):
    """The UV is constant along each ray in this camera. Reject mixed depth."""
    alpha = maps['alpha']
    valid = source_valid & maps['coherent'] & (alpha >= .95)
    valid &= np.isfinite(maps['depth']) & (np.abs(source_depth - maps['depth']) <= .035 * source_depth)
    textured = np.where(valid[..., None], reference_rgb * alpha[..., None], maps['rgb'])
    return textured, valid


def run(job, output, *, long_edge=3840, color_ply=None, backend=None, device='cuda', stripe_rows=256):
    job = Path(job).resolve(strict=True)
    out = Path(output).absolute()
    if any(out.resolve().is_relative_to(p) for p in (job, Path(__file__).resolve().parents[2])):
        raise ValueError('output must be outside inputs and repository')
    seals = {}
    row, base_ply, photo_path = load_still(job, 'surface', seals)
    ply = Path(color_ply).resolve(strict=True) if color_ply else base_ply
    if ply != base_ply:
        seals[ply] = digest(ply)
    verify_seals(seals)
    if ply != base_ply:
        verify_color_only(base_ply, ply)
    ph, pw = row['native_hw']
    gh, gw = row['processed_hw']
    if not 1 <= long_edge <= max(ph, pw) or not 1 <= stripe_rows <= 512:
        raise ValueError(f'expected a non-upsampled long edge for the {pw}x{ph} source and a valid stripe height')
    h, w = round(ph * long_edge / max(ph, pw)), round(pw * long_edge / max(ph, pw))
    with Image.open(photo_path) as image:
        if image.size != (pw, ph):
            raise ValueError('native photo dimensions differ')
        target = np.asarray(image.convert('RGB').resize((w, h), Image.Resampling.LANCZOS))
    depth = np.load(job / row['depth'], allow_pickle=False)
    if depth.shape != (gh, gw):
        raise ValueError('processed depth dimensions differ')
    core = np.isfinite(depth) & (depth > 0)
    K = resize_crop(row['intrinsics'], w / gw, h / gh)
    raster = backend if backend is not None else RasterBackend()
    if backend is None and (device != 'cuda' or not torch.cuda.is_available()):
        raise RuntimeError('the full-frame comparison requires the Sharp2 CUDA worker')
    v, _ = read_vertices(ply, mmap=False)
    def tensor(x):
        return torch.as_tensor(x, dtype=torch.float32, device=device)[None]
    g = G(tensor(columns(v, ('x', 'y', 'z'))),
          tensor(np.exp(columns(v, ('scale_0', 'scale_1', 'scale_2')))),
          tensor(columns(v, ('rot_0', 'rot_1', 'rot_2', 'rot_3'))),
          tensor(to_linear(rgb_from_sh(columns(v, ('f_dc_0', 'f_dc_1', 'f_dc_2'))))),
          tensor(np.ascontiguousarray(expit(v['opacity']))))
    V = torch.eye(4, device=device)
    observed = torch.ones(len(v), dtype=torch.bool, device=device)
    plain = np.empty((h, w, 3), dtype=np.uint8)
    enhanced = np.empty_like(plain)
    mask = np.zeros((h, w), dtype=bool)
    xx = (np.arange(w) + .5) * gw / w - .5
    for top in range(0, h, stripe_rows):
        stop = min(top + stripe_rows, h)
        strip_K = resize_crop(K, 1., 1., 0, top)
        strip_K[:2, 2] += .5
        maps = render(g, observed, V, tensor(strip_K)[0], (stop - top, w), raster)
        maps = {key: val.cpu().numpy() for key, val in maps.items() if key in ('alpha', 'coherent', 'depth', 'rgb')}
        yy = (np.arange(top, stop) + .5) * gh / h - .5
        uv = np.stack(np.meshgrid(xx, yy), axis=-1)
        source_z, ok = strict_sample(depth, core, uv, inverse_depth=True)
        rgb, mask[top:stop] = texture_source_view(maps, to_linear(target[top:stop].astype(np.float32) / 255), source_z, ok)
        plain[top:stop] = np.rint(255 * to_srgb(maps['rgb'].clip(0, 1))).astype(np.uint8)
        enhanced[top:stop] = np.rint(255 * to_srgb(rgb.clip(0, 1))).astype(np.uint8)
        print(f'{stop}/{h} rows', flush=True)
    with staged_dataset(out) as stage:
        stage.mkdir()
        arrays = (('photo.png', target), ('sans_texture.png', plain), ('avec_texture.png', enhanced))
        fit = min(1., 720 / max(w, h))
        tw, th = round(w * fit), round(h * fit)
        sheet = Image.new('RGB', (tw * 3, th + 25), '#181818')
        labels = ImageDraw.Draw(sheet)
        for i, ((name, data), label) in enumerate(zip(arrays, ('Photo', 'RGB par splat', 'Photo projetee'))):
            image = Image.fromarray(data)
            image.save(stage / name)
            labels.text((i * tw + 6, 5), label, fill='white')
            sheet.paste(image.resize((tw, th), Image.Resampling.LANCZOS), (i * tw, 25))
        sheet.save(stage / 'preview.png')
        Image.fromarray(mask.astype(np.uint8) * 255).save(stage / 'support.png')
        verify_seals(seals)
        report = dict(schema='sharp2.full_photo_texture_projection/1', status='diagnostic_complete',
                      source_hw=[ph, pw], render_hw=[h, w], source_K=K.tolist(),
                      texture_pixels=int(mask.sum()), mode='source_camera_projection_with_depth_guard',
                      source_ply_sha256=seals[ply], input_sha256={str(k): v for k, v in seals.items()},
                      sptx_renderer_qualified=False, independent_view_validated=False, geometry_published=False)
        atomic_manifest(stage / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job')
    parser.add_argument('--output', required=True)
    parser.add_argument('--long-edge', type=int, default=3840)
    parser.add_argument('--color-ply')
    args = parser.parse_args()
    run(args.job, args.output, long_edge=args.long_edge, color_ply=args.color_ply)
    print(Path(args.output) / 'preview.png')

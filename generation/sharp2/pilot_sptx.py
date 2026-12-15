"""Export and reread one small Direct GS photo patch with the SPTEX CPU reference."""

import argparse
import json
from pathlib import Path
import shutil

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial.transform import Rotation
from scipy.special import expit

from camera_contract import resize_crop
from canonical_ply import write
from compare_direct_photo import crop_box, load_still
from dataset_transaction import staged_dataset
from export_ue_texture import FILES, HEADER, export
from inspect_uv0 import verify_seals
from master_asset import describe
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from photo_uv import mappings, native_support, photo_camera, project
from photo_uv_reference import render
from pilot_color_batch import verify_color_only
from ply_audit import REQUIRED, columns, read_vertices
from refine_direct import rgb_from_sh
from subject_density_guard import SubjectGuard


def geometry(v):
    p = columns(v, ('x', 'y', 'z'))
    q = columns(v, ('rot_0', 'rot_1', 'rot_2', 'rot_3'))
    R = Rotation.from_quat(q[:, [1, 2, 3, 0]]).as_matrix()
    return dict(means=p, quats=q, normal=R[:, :, 2],
                scales=np.exp(columns(v, ('scale_0', 'scale_1', 'scale_2'))),
                opacities=expit(v['opacity']),
                srgb=rgb_from_sh(columns(v, ('f_dc_0', 'f_dc_1', 'f_dc_2'))))


def read_runtime(stage):
    manifest = describe(stage)
    runtime = stage / 'runtime'
    with (runtime / 'texture.sptx').open('rb') as stream:
        _, _, _, n, ph, pw, gh, gw, flags, _, *K = HEADER.unpack(stream.read(HEADER.size))
        if flags:
            raise ValueError('this pilot supports RGB-only SPTEX')
        rows = np.fromfile(stream, '<f4', n * 16).reshape(n, 16)
        rgba = np.fromfile(stream, 'u1', ph * pw * 4).reshape(ph, pw, 4)
        depth = np.fromfile(stream, '<f4', gh * gw).reshape(gh, gw)
    photo_K = np.array(K[:9]).reshape(3, 3)
    v, _ = read_vertices(runtime / 'surface.ply', mmap=False)
    data = geometry(v)
    if not np.array_equal(rows[:, :3], data['means']):
        raise ValueError('SPTEX and PLY row centers differ')
    mapping = dict(frame=Rotation.from_quat(data['quats'][:, [1, 2, 3, 0]]).as_matrix(),
                   photo_K=photo_K, grid_from_photo=resize_crop(np.eye(3), gw / pw, gh / ph),
                   uv_center=rows[:, 9:11], uv_jacobian=rows[:, 11:15].reshape(n, 2, 2))
    y, x = np.nonzero(rgba[..., 3])
    left, top = int(x.min()), int(y.min())
    crop = rgba[top:int(y.max()) + 1, left:int(x.max()) + 1].copy()
    wh = [crop.shape[1], crop.shape[0]]
    mapping['photo_K'] = resize_crop(photo_K, 1., 1., left, top)
    A = mapping['grid_from_photo']
    A[:2, 2] += A[:2, :2] @ [left, top]
    mapping['uv_center'] = (mapping['uv_center'] * [pw, ph] - [left, top]) / wh
    mapping['uv_jacobian'] = mapping['uv_jacobian'] * (np.array([pw, ph]) / wh)[None, :, None]
    return manifest, data, mapping, crop, depth


def render_patch(data, mapping, rgba, depth, K, size, view, *, max_pairs=8_000_000):
    # A perspective projection of the tangent rectangle is bounded by the
    # corner projections when all corner depths are positive. Keep uncertain
    # rows in every tile and let the exact ray test decide their coverage.
    tangent = mapping['frame'][:, :, :2] * data['scales'][:, None, :2]
    corners = data['means'][:, None, :] + np.einsum('nij,kj->nki', tangent,
                    3.5 * np.array([[-1., -1.], [-1., 1.], [1., -1.], [1., 1.]]))
    corners = corners @ view[:3, :3].T + view[:3, 3]
    uncertain = (corners[..., 2] <= 0).any(axis=1)
    pixels = project(corners, K)
    lo, hi = pixels.min(axis=1), pixels.max(axis=1)
    side = min(size, int(np.sqrt(max_pairs / len(tangent))))
    if side < 1:
        raise ValueError('CPU reference budget cannot render one pixel')
    result = {key: np.zeros((size, size, 3), dtype=np.uint8) for key in ('flat', 'exact', 'affine')}
    result['alpha'] = np.zeros((size, size), dtype=np.float32)
    result['texture_share'] = np.zeros((size, size), dtype=np.float32)
    totals = dict(ray_surfel_samples=0, exact_texture_samples=0, affine_texture_samples=0, normal_samples=0)
    texture = rgba[..., :3]
    support, core = rgba[..., 3] != 0, depth > 0
    for y in range(0, size, side):
        for x in range(0, size, side):
            bottom, right = min(y + side, size), min(x + side, size)
            keep = uncertain | ((lo <= [right, bottom]).all(axis=1) & (hi >= [x - 1, y - 1]).all(axis=1))
            if not keep.any():
                continue
            local = {key: data[key][keep] for key in data}
            uv = dict(mapping)
            for key in ('frame', 'uv_center', 'uv_jacobian'):
                uv[key] = uv[key][keep]
            images, stats = render(local, uv, texture, support, depth, core, resize_crop(K, 1., 1., x, y),
                                   (bottom - y, right - x), view=view, max_pairs=max_pairs, track_texture=True)
            for key, image in images.items():
                result[key][y:bottom, x:right] = image
            for key in totals:
                totals[key] += stats[key]
    return result, dict(**totals, tile_side=side, invalid_texture_policy='same alpha; constant surface color fallback',
                        independent_view_validated=False)


def run(batch_report, case_number, destination, center, size=96, *, render_size=None):
    render_size = size if render_size is None else render_size
    if not 16 <= size <= 192:
        raise ValueError('CPU pilot crop size must be 16 to 192 pixels')
    if not size <= render_size <= 512:
        raise ValueError('render size must be at least the photo crop size and at most 512 pixels')
    batch_report = Path(batch_report).resolve(strict=True)
    seals = {batch_report: digest(batch_report)}
    batch = json.loads(batch_report.read_text(encoding='utf-8'))
    if batch.get('schema') != 'sharp2.color_photo_batch/1' or not 1 <= case_number <= len(batch['cases']):
        raise ValueError('expected a valid color batch case number')
    case = batch['cases'][case_number - 1]
    if case.get('decision') != 'accepted' or not case.get('candidate_ply'):
        raise ValueError('select a case with accepted color-only output')
    source = Path(case['source_ply']).resolve(strict=True)
    refined = Path(case['candidate_ply']).resolve(strict=True)
    job = source.parent.parent
    out = Path(destination).absolute()
    if any(out.resolve().is_relative_to(p) for p in (job, batch_report.parent, Path(__file__).resolve().parents[2])):
        raise ValueError('choose a new output directory outside the batch and repository')
    row, base_ply, photo_path = load_still(job, 'surface', seals)
    if base_ply != source or seals[source] != case['source_sha256']:
        raise ValueError('batch and source PLY differ')
    seals[refined] = digest(refined)
    verify_seals(seals)
    verify_color_only(source, refined)
    v, _ = read_vertices(refined, mmap=False)
    gh, gw = row['processed_hw']
    ph, pw = row['native_hw']
    K = np.asarray(row['intrinsics'])
    kp, A = photo_camera(K, (gh, gw), (ph, pw))
    box = crop_box(pw, ph, *center, size)
    x0, y0, x1, y1 = box
    yy, xx = np.ogrid[:gh, :gw]
    # The chosen patch is explicit support, not a subject segmentation mask.
    core = ((xx >= A[0, 0] * (x0 - size) + A[0, 2]) & (xx < A[0, 0] * (x1 + size) + A[0, 2])
            & (yy >= A[1, 1] * (y0 - size) + A[1, 2]) & (yy < A[1, 1] * (y1 + size) + A[1, 2]))
    depth = np.load(job / row['depth'], allow_pickle=False)
    core &= np.isfinite(depth) & (depth > 0)
    xy = project(columns(v, ('x', 'y', 'z')), K)
    pixels = np.rint(xy).astype(np.int32)
    if not np.allclose(xy, pixels, rtol=0, atol=1e-3) or not np.all((pixels >= 0) & (pixels < [gw, gh])):
        raise ValueError('unbound source PLY samples')
    ids = np.flatnonzero(core[pixels[:, 1], pixels[:, 0]])
    data = geometry(v[ids])
    data['uv'] = pixels[ids]
    ids = ids[SubjectGuard(core).safe(data, K)]
    if not len(ids):
        raise ValueError('no protected splats in the selected patch')
    data = geometry(v[ids])
    mapping = mappings(data, K, (gh, gw), (ph, pw))
    support = native_support(depth, core, A, (ph, pw))
    with staged_dataset(out) as stage:
        stage.mkdir()
        # Scratch copy of the photo stays beside the destination, never in %TEMP%.
        inputs = stage.parent / 'inputs'
        inputs.mkdir()
        write(inputs / 'surface.ply', v[ids][list(REQUIRED)])
        shutil.copyfile(photo_path, inputs / 'photo.png')
        np.savez_compressed(inputs / 'support.npz', depth=depth, core=core, native_core=support)
        np.savez_compressed(inputs / 'photo_uv.npz', **mapping, source_uv_integer=pixels[ids],
                            source_row=ids, schema='sharp2.photo_uv.rows/1')
        atomic_manifest(inputs / 'report.json', dict(schema='sharp2.photo_uv/1', status='diagnostic_complete',
                        background_gaussians_added=0, geometry_grid_hw=[gh, gw], photo_hw=[ph, pw],
                        stats=dict(gaussians=len(ids)), geometry_K=K.tolist(), photo_K=kp.tolist(),
                        input_sha256=dict(native_rgb=seals[photo_path]), files={p: digest(inputs / p) for p in FILES}))
        export(inputs, stage / 'runtime')
        master, data, mapping, rgba, z = read_runtime(stage)
        atomic_manifest(stage / 'master.json', master)
        n = len(ids)
        scale = render_size / size
        k = resize_crop(kp, scale, scale, x0, y0)
        pivot = np.median(data['means'], axis=0)
        panel = max(176, render_size)
        stride = render_size + 22
        preview = Image.new('RGB', (3 * panel, 2 * stride), '#191919')
        labels = ImageDraw.Draw(preview)
        with Image.open(photo_path) as image:
            photo = image.convert('RGB')
            photo.crop(box).save(stage / 'photo_crop.png')
            target_rgb = np.asarray(photo.resize((render_size, render_size), Image.Resampling.BILINEAR, box=box),
                                    dtype=float)
            del photo
        results = []
        for i, angle in enumerate((0, 15)):
            V = np.eye(4)
            V[:3, :3] = Rotation.from_euler('y', angle, degrees=True).as_matrix()
            V[:3, 3] = pivot - V[:3, :3] @ pivot
            images, stats = render_patch(data, mapping, rgba, z, k, render_size, V)
            alpha = images['alpha']
            share = images['texture_share']
            stats['projective_texture_alpha_share'] = (
                float((alpha * share).sum(dtype=np.float64) / alpha.sum(dtype=np.float64)) if alpha.any() else None)
            opaque = alpha >= .95
            stats['opaque_pixels'] = int(opaque.sum())
            stats['opaque_pixels_with_90pct_texture'] = int((opaque & (share >= .90)).sum())
            for name in ('flat', 'exact'):
                Image.fromarray(images[name]).save(stage / f'yaw_{angle:02d}_{name}.png')
            Image.fromarray(np.rint(share.clip(0, 1) * 255).astype(np.uint8)).save(
                stage / f'yaw_{angle:02d}_texture_share.png')
            if angle == 0:
                mask = opaque
                stats['source_pixels'] = int(mask.sum())
                stats['source_rgb_mae_8bit'] = {
                    name: float(np.mean(np.abs(images[name][mask] - target_rgb[mask]))) if mask.any() else None
                    for name in ('flat', 'exact', 'affine')}
            for j, (name, label) in enumerate((('flat', 'RGB par splat'), ('exact', 'SPTEX projectif'), ('affine', 'SPTEX affine'))):
                labels.text((j * panel + 6, i * stride + 4), f'{angle} deg | {label}', fill='white')
                preview.paste(Image.fromarray(images[name]),
                              (j * panel + (panel - render_size) // 2, i * stride + 22))
            results.append(dict(angle=angle, **stats))
        preview.save(stage / 'preview.png')
        verify_seals(seals)
        report = dict(schema='sharp2.sptx_patch_pilot/1', case=case_number, crop_xyxy=list(box),
                      reference_render_hw=[render_size] * 2, rows=n, views=results,
                      renderer_qualified=False, independent_view_validated=False, geometry_published=False)
        atomic_manifest(stage / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch_report')
    parser.add_argument('--case', type=int, default=4)
    parser.add_argument('--center', type=float, nargs=2, required=True, metavar=('U', 'V'))
    parser.add_argument('--size', type=int, default=96)
    parser.add_argument('--render-size', type=int, help='trace this many pixels per side in the same photo crop')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    run(args.batch_report, args.case, args.output, args.center, args.size, render_size=args.render_size)
    print(Path(args.output) / 'preview.png')

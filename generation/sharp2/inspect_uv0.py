"""Build sparse UV0 observations from one sealed 9E or Direct GS surface."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from camera_contract import intrinsics, resize_crop
from dataset_transaction import staged_dataset
from direct_xyz import require
from hd_context import load as load_context
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from native_surface_artifacts import load_candidate, projected_sigma, stats
from photo_uv import photo_camera, project
from ply_audit import audit, columns, read_vertices
from refine_direct import sh_from_rgb


CANDIDATES = ('sapiens_native', 'dp2_native')


def raster_shape(value):
    require(isinstance(value, list) and len(value) == 2
            and all(type(size) is int and size > 0 for size in value), 'invalid raster dimensions')
    return tuple(value)


def verify_seals(seals):
    for path, sha in seals.items():
        require(digest(path) == sha, f'input seal mismatch: {path}')


def projection(candidate, meta, data, reference_K, hw, observations):
    if candidate == 'dp2_native':
        K = intrinsics(meta['reference_K'])
        require(np.allclose(K, reference_K, rtol=0, atol=1e-8), 'DP2 camera/context mismatch')
        provenance = 'sealed_dp2_reference'
    else:
        if meta.get('footprint_K') is None:
            return None
        K = intrinsics(meta['footprint_K'])
        provenance = 'sapiens_implicit_camera_hypothesis'

    center = project(data['means'], K)
    sigma = projected_sigma(data, K)
    delta = np.linalg.norm(center - data['uv'], axis=1)
    h, w = hw
    outside = np.any((center < -.5) | (center >= np.array([w, h]) - .5), axis=1)
    observations.update(projected_xy_px=center, projected_sigma_px=sigma)
    return dict(
        K=K.tolist(),
        K_provenance=provenance,
        raster_hw=list(hw),
        centers_outside_raster=int(outside.sum()),
        center_to_sample_distance_px=stats(delta),
        minor_sigma_px=stats(sigma[:, 0]),
        major_sigma_px=stats(sigma[:, 1]),
    )


def run(native_report, output, *, candidate):
    require(candidate in CANDIDATES, 'select one original native candidate')
    report_path = Path(native_report).resolve(strict=True)
    report_sha = digest(report_path)
    native = json.loads(report_path.read_text(encoding='utf-8-sig'))
    require(native['schema'] == 'sharp2.native_surface_candidates/1'
            and native['status'] == 'diagnostic_complete', 'expected completed native export')
    require(isinstance(native['case'], str) and bool(native['case'].strip()), 'native export case required')
    require(candidate in native['variants'], 'selected candidate missing from native export')
    meta = native['variants'][candidate]
    h, w = hw = raster_shape(native['grid_hw'])
    stride = native['stride']
    require(h * w <= 16_000_000 and type(stride) is int and stride >= 1, 'invalid grid or stride')

    seals = {Path(path).resolve(strict=True): sha for path, sha in native['input_sha256'].items()}
    contexts = [path for path in seals if path.name == 'context.json']
    require(len(contexts) == 1, 'native export must seal one HD context')
    context_path = contexts[0]
    seals[report_path] = report_sha
    verify_seals(seals)
    context, image, reference_K = load_context(context_path.parent)
    image = image.resolve(strict=True)
    require(image in seals and seals[image] == context['rgb_sha256'],
            'native export must seal the context RGB')
    require(raster_shape(context['target_hw']) == hw, 'native export grid differs from HD context')

    repo = Path(__file__).resolve().parent
    if repo.name == 'sharp2' and repo.parent.name == 'generation':
        repo = repo.parent.parent
    out = Path(output).resolve()
    protected = [repo, report_path.parent, Path(context['job']).resolve(),
                 *(path.parent for path in seals)]
    require(not Path(output).is_symlink() and not out.exists()
            and not any(out.is_relative_to(path) for path in protected),
            'fresh output outside inputs and repository required')

    native_h, native_w = raster_shape(context['native_hw'])
    processed_hw = context.get('processed_hw')
    if processed_hw is not None:
        raster_shape(processed_hw)
    native_to_hd = resize_crop(np.eye(3), w / native_w, h / native_h)
    native_rgb_sha = None
    if processed_hw is not None and context.get('frame'):
        suffix = '.png' if processed_hw == context['native_hw'] else '.native.png'
        native_rgb = Path(context['job']) / 'cache' / (context['frame'] + suffix)
        native_rgb_sha = context.get('source_sha256', {}).get(str(native_rgb))

    data, artifact_seals = load_candidate(report_path.parent, candidate, meta, hw, stride)
    seals.update(artifact_seals)
    uv = data['uv'].astype(np.int32, copy=False)
    x, y = uv.T
    with Image.open(image) as im:
        rgb = np.asarray(im.convert('RGB'))[y, x]
    require(np.allclose(data['srgb'], rgb.astype(np.float32) / 255, rtol=0, atol=1e-6),
            'candidate colors differ from sealed RGB at source pixels')

    rows = len(uv)
    grid_samples = ((h + stride - 1) // stride) * ((w + stride - 1) // stride)
    observations = dict(
        source_row=np.arange(rows, dtype=np.int32),
        uv=uv,
        uv0=(uv + .5) / np.array([w, h]),
        rgb=rgb,
    )
    camera_projection = projection(candidate, meta, data, reference_K, hw, observations)
    source = meta['source']
    raw_hw = source.get('raw_inference_hw') if candidate == 'sapiens_native' else None
    if raw_hw is not None:
        raster_shape(raw_hw)
    result = dict(
        schema='sharp2.uv0_observations/1',
        status='diagnostic_complete',
        case=native['case'],
        domain=native['domain'],
        candidate=candidate,
        source=source,
        precision=meta.get('precision'),
        ply_sha256=meta['ply_sha256'],
        context_sha256=seals[context_path],
        rgb_hd_sha256=seals[image],
        native_rgb_sha256_recorded=native_rgb_sha,
        reference_K=reference_K.tolist(),
        native_to_hd=native_to_hd.tolist(),
        resolutions=dict(native_rgb_hw=context['native_hw'], processed_hw=processed_hw,
                         hd_hw=list(hw), raw_inference_hw=raw_hw, render_hw=None),
        sampling=dict(rows=rows, stride=stride, hd_pixels=h * w, sampled_pixels=rows,
                      pixels_outside_stride_grid=h * w - grid_samples,
                      unsampled_on_stride_grid=grid_samples - rows),
        projection=camera_projection,
        optical_coverage=None,
        independent_visibility=None,
        frequency_detail=None,
        diagnostic_only=True,
        metric_validated=False,
        independent_view_validated=False,
        geometry_published=False,
        F_ready=False,
        input_sha256={str(path): sha for path, sha in seals.items()},
    )
    out.mkdir(parents=True, exist_ok=False)
    artifact = out / 'observations.npz'
    np.savez_compressed(artifact, **observations)
    verify_seals(seals)
    result.update(observations=artifact.name, observations_sha256=digest(artifact))
    atomic_manifest(out / 'report.json', result)
    return result


def direct_previews(stage, hw, uv, processed_rgb, native_rgb):
    x, y = uv.T
    support = np.zeros(hw, dtype=np.uint8)
    support[y, x] = 255
    processed = np.zeros((*hw, 3), dtype=np.uint8)
    native = np.zeros_like(processed)
    processed[y, x], native[y, x] = processed_rgb, native_rgb
    delta = np.zeros_like(support)
    delta[y, x] = np.rint(np.abs(processed_rgb.astype(np.int16) - native_rgb).mean(axis=1)).astype(np.uint8)
    maps = {'support': (support, 'Source pixel coverage'),
            'processed_rgb': (processed, 'Processed RGB samples'),
            'native_rgb': (native, 'Native RGB samples'),
            'rgb_difference': (delta, 'Mean RGB difference (0-255)')}
    result = {}
    tile = (420, 560)
    sheet = Image.new('RGB', (2 * tile[0], 2 * (tile[1] + 28)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for i, (name, (pixels, label)) in enumerate(maps.items()):
        path = stage / f'{name}.png'
        image = Image.fromarray(pixels)
        image.save(path)
        result[name] = dict(file=path.name, sha256=digest(path))
        left, top = i % 2 * tile[0], i // 2 * (tile[1] + 28)
        draw.text((left + 8, top + 8), label, fill='white')
        image.thumbnail(tile, Image.Resampling.BOX)
        sheet.paste(image, (left + (tile[0] - image.width) // 2, top + 28))
    path = stage / 'preview.png'
    sheet.save(path)
    result['sheet'] = dict(file=path.name, sha256=digest(path))
    return result


def run_direct_job(job, output, *, preview_maps=False):
    """Recover the source raster samples of a completed Direct GS surface still."""
    job = Path(job).resolve(strict=True)
    out = Path(output).resolve()
    repo = Path(__file__).resolve().parents[2]
    require(not Path(output).is_symlink() and not out.exists()
            and not any(out.is_relative_to(path) for path in (job, repo)),
            'fresh output outside inputs and repository required')

    animation, manifest, cache = (job / name for name in
                                 ('animation.json', 'metric_local.json', 'cache/complete.json'))
    seals = {path: digest(path) for path in (animation, manifest, cache)}
    meta = json.loads(animation.read_text(encoding='utf-8'))
    local = json.loads(manifest.read_text(encoding='utf-8'))
    require(meta.get('kind') == 'image' and meta.get('quality') == 'direct'
            and meta.get('sampling') == 'surface' and len(meta['frames']) == 1,
            'expected a completed Direct GS surface still')
    require(local.get('frame') == 'metric_camera_z_m' and len(local['views']) == 1,
            'expected one local geometry record')
    row = local['views'][0]
    name = meta['frames'][0]['name']
    require(name.isascii() and name.isdecimal() and row['index'] == 0
            and row['source_frame'] == meta['frames'][0]['frame'], 'mismatched frame')
    expected = dict(ply=job / 'PLY' / f'{name}.ply', depth=job / 'metric_artifacts' / f'{name}.npy',
                    image=job / 'cache' / f'{name}.png')
    for key, path in expected.items():
        require((job / row[key]).resolve() == path.resolve() and path.resolve().is_relative_to(job),
                f'unexpected {key} path')
        seals[path] = row['sha256'][key]
    h, w = hw = raster_shape(row['processed_hw'])
    H, W = native_hw = raster_shape(row['native_hw'])
    require(not preview_maps or h * w <= 16_000_000, 'processed raster too large for preview maps')
    native = job / 'cache' / (f'{name}.native.png' if native_hw != hw else f'{name}.png')
    cache_hashes = json.loads(cache.read_text(encoding='utf-8'))
    require(native.resolve().is_relative_to(job) and cache_hashes[expected['image'].name] == seals[expected['image']],
            'cache and local image seals differ')
    seals[native] = cache_hashes[native.name]
    verify_seals(seals)

    ply = expected['ply']
    check = audit(ply, mmap=False)
    require(check['status'] == 'passed' and not check['nonpositive_z']
            and not any(key.startswith('f_rest_') for key in check['fields']), 'invalid Direct GS PLY')
    vertices, _ = read_vertices(ply, mmap=False)
    xyz = columns(vertices, ('x', 'y', 'z'))
    K = intrinsics(row['intrinsics'])
    center = project(xyz, K)
    rounded = np.rint(center)
    require(np.allclose(center, rounded, atol=1e-3, rtol=0)
            and np.all((rounded >= 0) & (rounded < [w, h])), 'PLY centers do not match source pixels')
    uv = rounded.astype(np.int32)
    x, y = uv.T
    require(len(np.unique(y.astype(np.int64) * w + x)) == len(uv), 'duplicate processed pixels')
    depth = np.load(expected['depth'], mmap_mode='r', allow_pickle=False)
    require(depth.shape == hw and np.allclose(xyz[:, 2], depth[y, x], rtol=1e-6, atol=1e-6),
            'PLY depth differs from the sealed raster')
    with Image.open(expected['image']) as image:
        require(image.size == (w, h), 'processed RGB dimensions differ')
        colors = np.asarray(image.convert('RGB'))[y, x]
    require(np.allclose(columns(vertices, ('f_dc_0', 'f_dc_1', 'f_dc_2')),
                        sh_from_rgb(colors.astype(np.float32) / 255), atol=1e-6, rtol=0),
            'PLY colors differ from the sealed processed RGB')
    native_K, transform = photo_camera(K, hw, native_hw)
    uv0 = (uv + .5) / np.array([w, h])
    native_xy = uv0 * [W, H] - .5
    nx, ny = np.floor(native_xy + .5).astype(np.int32).T
    with Image.open(native) as image:
        require(image.size == (W, H), 'native RGB dimensions differ')
        native_rgb = np.asarray(image.convert('RGB'))[ny, nx]

    result = dict(schema='sharp2.direct_uv0_observations/1', status='diagnostic_complete',
                  candidate='direct_surface', rows=len(uv), processed_hw=list(hw), native_hw=list(native_hw),
                  reference_K=K.tolist(), native_K=native_K.tolist(), native_to_processed=transform.tolist(),
                  ply_sha256=seals[ply], native_rgb_sha256=seals[native],
                  diagnostic_only=True, geometry_published=False, independent_view_validated=False, metric_validated=False,
                  F_ready=False, input_sha256={str(path): sha for path, sha in seals.items()})
    with staged_dataset(out) as stage:
        stage.mkdir()
        artifact = stage / 'observations.npz'
        np.savez_compressed(artifact, source_row=np.arange(len(uv), dtype=np.int32), uv=uv, uv0=uv0,
                            rgb=colors, native_xy_px=native_xy, native_rgb_nearest=native_rgb)
        if preview_maps:
            result['preview_maps'] = direct_previews(stage, hw, uv, colors, native_rgb)
        verify_seals(seals)
        result.update(observations=artifact.name, observations_sha256=digest(artifact))
        atomic_manifest(stage / 'report.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--native-report')
    source.add_argument('--direct-job')
    parser.add_argument('--candidate', choices=CANDIDATES)
    parser.add_argument('--preview-maps', action='store_true', help='save raster previews for a Direct GS job')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    if bool(args.native_report) != bool(args.candidate):
        parser.error('--candidate must accompany --native-report only')
    if args.preview_maps and not args.direct_job:
        parser.error('--preview-maps requires --direct-job')
    report = (run(args.native_report, args.output, candidate=args.candidate) if args.native_report
              else run_direct_job(args.direct_job, args.output, preview_maps=args.preview_maps))
    print(report['status'], Path(args.output) / 'report.json')

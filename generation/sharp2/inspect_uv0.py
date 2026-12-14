"""Build a sparse UV0 diagnostic for one sealed 9E native surface on CPU."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from camera_contract import intrinsics, resize_crop
from direct_xyz import require
from hd_context import load as load_context
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from native_surface_artifacts import load_candidate, projected_sigma, stats
from photo_uv import project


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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-report', required=True)
    parser.add_argument('--candidate', choices=CANDIDATES, required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    report = run(**vars(args))
    print(report['status'], Path(args.output) / 'report.json')

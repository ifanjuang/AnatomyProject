import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from camera_contract import resize_crop
from canonical_ply import write as write_ply
from inspect_uv0 import run, run_direct_job
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from native_surface_artifacts import projected_sigma
from ply_audit import read_vertices
from qualify_native_surfaces import run as export_native
from refine_direct import sh_from_rgb
from test_direct_xyz import scene


@pytest.fixture
def native_exports(tmp_path):
    points, z, alpha, rgb, K = scene()
    h, w = z.shape
    points[..., 0] += .08
    alpha[6:12, 8:16] = 0
    job = tmp_path / 'job'
    original = job / 'cache' / '000000.native.png'
    original.parent.mkdir(parents=True)
    Image.fromarray(rgb.repeat(2, axis=0).repeat(2, axis=1)).save(original)
    context = tmp_path / 'context'
    context.mkdir()
    image = context / 'rgb.png'
    with Image.open(original) as im:
        im.resize((w, h), Image.Resampling.LANCZOS).save(image)
    context_report = context / 'context.json'
    atomic_manifest(context_report, dict(
        schema='sharp2.hd_context/1', status='diagnostic_only', job=str(job),
        frame='000000', source_sha256={str(original): digest(original)},
        rgb_sha256=digest(image), target_hw=[h, w], native_hw=[h * 2, w * 2],
        processed_hw=[h // 2, w // 2],
        reference_K=K.tolist(), native_K=resize_crop(K, 2, 2).tolist(),
    ))
    case = 'pilot:source'
    revision = 'a' * 40
    mask_sha = 'b' * 64
    point_npz = tmp_path / 'point' / 'pointmap.npz'
    point_npz.parent.mkdir()
    np.savez(
        point_npz, points=points, alpha=alpha, axes=np.eye(3),
        rgb_to_map=[[1, 0, 0], [0, 1, 0]], image_sha256=digest(image), mask_sha256=mask_sha,
        model_id='synthetic-point', model_revision=revision, raw_inference_hw=[h // 2, w // 2],
        convention='sapiens2_hf_xyz_explicit', pointmap_stage='metric_postprocessed',
    )
    provider_K = K.copy()
    provider_K[0, 2] -= .5
    point_row = dict(
        context=str(context), context_sha256=digest(context_report),
        artifact=str(point_npz), artifact_sha256=digest(point_npz), mask_sha256=mask_sha,
        returncode=0, camera_report=dict(reprojection=dict(
            implicit_camera=dict(intrinsics=provider_K.tolist()),
        )),
    )
    point_report = tmp_path / 'reports' / 'point.json'
    atomic_manifest(point_report, dict(
        schema='sharp2.9e.pointmap_batch/1', model='synthetic-point', revision=revision,
        precision='fp32', axes_hypothesis=np.eye(3).tolist(), cases={case: point_row},
    ))
    dp2_npz = tmp_path / 'dp2' / 'evidence.npz'
    dp2_npz.parent.mkdir()
    np.savez(dp2_npz, depth=z, image_sha256=digest(image), context_sha256=digest(context_report),
             reference_intrinsics=K, representation='camera_z_m')
    dp2_evidence = dict(
        schema='sharp2.hd_evidence/1', mode='dp2', model='synthetic-dp2', target_hw=[h, w],
        artifact_sha256=digest(dp2_npz), rgb_sha256=digest(image), context_sha256=digest(context_report),
    )
    atomic_manifest(dp2_npz.with_name('report.json'), dp2_evidence)
    dp2_report = point_report.with_name('depth.json')
    atomic_manifest(dp2_report, dict(
        schema='sharp2.9e.evidence_batch/1', stage='dp2', execute=True,
        cases={case: dict(context=str(context), artifact=str(dp2_npz), artifact_sha256=digest(dp2_npz),
                          status='evidence_ready', returncode=0, report=dp2_evidence)},
    ))
    sapiens = tmp_path / 'sapiens-native'
    dp2 = tmp_path / 'dp2-native'
    export_native(case, sapiens, point_report=point_report, stride=2)
    export_native(case, dp2, dp2_report=dp2_report, scene=True, stride=2)
    return sapiens / 'report.json', dp2 / 'report.json', image, original, z, K, provider_K


def test_uv0_observations_keep_pixels_and_projection_separate(native_exports, tmp_path):
    sapiens, _, image, original, z, K, provider_K = native_exports
    native = json.loads(sapiens.read_text(encoding='utf-8'))
    ply = sapiens.parent / native['variants']['sapiens_native']['ply']
    samples = ply.with_name('samples.npz')
    seals = {Path(path): sha for path, sha in native['input_sha256'].items()}
    seals.update({path: digest(path) for path in (sapiens, ply, samples, original)})

    output = tmp_path / 'uv0'
    report = run(sapiens, output, candidate='sapiens_native')
    assert report['status'] == 'diagnostic_complete'
    assert report['observations_sha256'] == digest(output / 'observations.npz')
    assert report['rgb_hd_sha256'] == digest(image)
    assert report['native_rgb_sha256_recorded'] == digest(original)
    assert report['resolutions'] == dict(native_rgb_hw=[48, 64], processed_hw=[12, 16],
                                         hd_hw=[24, 32], raw_inference_hw=[12, 16], render_hw=None)
    np.testing.assert_array_equal(report['reference_K'], K)
    np.testing.assert_array_equal(report['projection']['K'], provider_K)
    assert report['projection']['K_provenance'] == 'sapiens_implicit_camera_hypothesis'
    np.testing.assert_array_equal(report['native_to_hd'], [[.5, 0, -.25], [0, .5, -.25], [0, 0, 1]])
    assert not report['F_ready'] and not report['geometry_published'] and not report['metric_validated']
    assert report['optical_coverage'] is report['independent_visibility'] is report['frequency_detail'] is None

    with (
        np.load(output / 'observations.npz', allow_pickle=False) as data,
        np.load(samples, allow_pickle=False) as source,
        Image.open(image) as im,
    ):
        x, y = source['uv'].T
        np.testing.assert_array_equal(data['source_row'], np.arange(len(x)))
        np.testing.assert_array_equal(data['uv'], source['uv'])
        np.testing.assert_allclose(data['uv0'], (source['uv'] + .5) / [32, 24])
        np.testing.assert_array_equal(data['rgb'], np.asarray(im)[y, x])
        np.testing.assert_allclose(data['projected_xy_px'][:, 0], x + .08 * K[0, 0] / z[y, x] - .5,
                                   atol=1e-5)
        np.testing.assert_allclose(data['projected_xy_px'][:, 1], y, atol=1e-5)
        assert np.all(data['projected_sigma_px'] > 0)
        assert report['sampling']['unsampled_on_stride_grid'] == (24 // 2) * (32 // 2) - len(x)
        assert report['sampling']['unsampled_on_stride_grid'] > 0
        assert report['sampling']['pixels_outside_stride_grid'] == 24 * 32 - (24 // 2) * (32 // 2)
    assert {path: digest(path) for path in seals} == seals


def test_uv0_single_dp2_uses_sealed_reference_camera(native_exports, tmp_path):
    _, dp2, _, _, _, K, _ = native_exports
    output = tmp_path / 'depth-uv0'
    report = run(dp2, output, candidate='dp2_native')
    assert report['domain'] == 'scene'
    assert report['resolutions']['raw_inference_hw'] is None
    assert report['projection']['K_provenance'] == 'sealed_dp2_reference'
    np.testing.assert_array_equal(report['projection']['K'], K)
    with np.load(output / 'observations.npz', allow_pickle=False) as data:
        np.testing.assert_allclose(data['projected_xy_px'], data['uv'], atol=1e-5)
    with pytest.raises(ValueError, match='fresh output'):
        run(dp2, output, candidate='dp2_native')


def test_uv0_without_provider_camera_leaves_projection_unknown(native_exports, tmp_path):
    sapiens, _, _, _, _, _, _ = native_exports
    native = json.loads(sapiens.read_text(encoding='utf-8'))
    native['variants']['sapiens_native']['footprint_K'] = None
    atomic_manifest(sapiens, native)
    output = tmp_path / 'uv0'
    report = run(sapiens, output, candidate='sapiens_native')
    assert report['projection'] is None
    assert report['sampling']['sampled_pixels'] > 0
    with np.load(output / 'observations.npz', allow_pickle=False) as data:
        assert set(data.files) == {'source_row', 'uv', 'uv0', 'rgb'}


@pytest.mark.parametrize('modified', ['rgb', 'samples', 'source_pixel', 'color', 'camera'])
def test_uv0_rejects_mismatched_evidence(native_exports, tmp_path, modified):
    sapiens, dp2, image, _, _, _, _ = native_exports
    report_path, candidate, error = sapiens, 'sapiens_native', 'input seal mismatch'
    if modified == 'rgb':
        with image.open('ab') as stream:
            stream.write(b'changed')
    elif modified == 'samples':
        with (sapiens.parent / candidate / 'samples.npz').open('ab') as stream:
            stream.write(b'changed')
        error = 'candidate seal mismatch'
    elif modified == 'source_pixel':
        path = sapiens.parent / candidate / 'samples.npz'
        with np.load(path, allow_pickle=False) as data:
            uv, normal = data['uv'], data['normal']
        uv[0, 0] = -1
        np.savez_compressed(path, uv=uv, normal=normal)
        report = json.loads(sapiens.read_text(encoding='utf-8'))
        report['variants'][candidate]['samples_sha256'] = digest(path)
        atomic_manifest(sapiens, report)
        error = 'invalid source UV'
    elif modified == 'color':
        path = sapiens.parent / candidate / 'surface.ply'
        vertices, _ = read_vertices(path, mmap=False)
        vertices['f_dc_0'][0] = sh_from_rgb(.8)
        write_ply(path, vertices)
        report = json.loads(sapiens.read_text(encoding='utf-8'))
        report['variants'][candidate]['ply_sha256'] = digest(path)
        atomic_manifest(sapiens, report)
        error = 'candidate colors differ from sealed RGB'
    else:
        report_path, candidate, error = dp2, 'dp2_native', 'DP2 camera/context mismatch'
        report = json.loads(dp2.read_text(encoding='utf-8'))
        report['variants'][candidate]['reference_K'][0][2] += 1
        atomic_manifest(dp2, report)
    output = tmp_path / 'bad-uv0'
    with pytest.raises(ValueError, match=error):
        run(report_path, output, candidate=candidate)
    assert not output.exists()


def test_uv0_with_changed_input_does_not_finalize_manifest(native_exports, tmp_path, monkeypatch):
    sapiens, _, image, _, _, _, _ = native_exports
    save = np.savez_compressed

    def save_then_change_input(path, **arrays):
        save(path, **arrays)
        with image.open('ab') as stream:
            stream.write(b'changed during diagnostic')

    monkeypatch.setattr(np, 'savez_compressed', save_then_change_input)
    output = tmp_path / 'uv0'
    with pytest.raises(ValueError, match='input seal mismatch'):
        run(sapiens, output, candidate='sapiens_native')
    assert not (output / 'report.json').exists()


def test_projected_size_uses_camera_and_covariance():
    K = np.array([[120., 0, 7], [0, 200., 5], [0, 0, 1]])
    means = np.array([[0., 0, 2.], [0., 0, 2.]])
    scales = np.tile([.02, .04, .01], (2, 1))
    quats = np.array([[1., 0, 0, 0], [2 ** -.5, 0, 0, 2 ** -.5]])
    sizes = np.array([[1.2, 4.0], [2.0, 2.4]])
    np.testing.assert_allclose(projected_sigma(dict(means=means, scales=scales, quats=quats), K), sizes)
    np.testing.assert_allclose(
        projected_sigma(dict(means=3 * means, scales=3 * scales, quats=quats), K), sizes)


def test_direct_job_uv0_from_normal_engine_export(tmp_path):
    from compare_direct_photo import run as compare_direct_photo
    from compare_full_photo_texture import run as compare_full_photo_texture
    from engine import depth_signature, seal_depth
    from reference_raster import ReferenceRaster

    source = tmp_path / 'source.png'
    native = np.random.default_rng(42).integers(0, 256, (16, 24, 3), dtype=np.uint8)
    Image.fromarray(native).save(source)
    previous = tmp_path / 'previous'
    cache = previous / 'cache'
    cache.mkdir(parents=True)
    Image.fromarray(native).save(cache / '000000.native.png')
    Image.fromarray(native).resize((12, 8)).save(cache / '000000.png')
    np.savez(cache / '000000.npz', depth=np.full((8, 12), 2., np.float32), focallength_px=24.)
    settings = SimpleNamespace(input=str(source), start=0, end=None, step=1, focal=0., model='l',
                               precision='auto', temporal='buffered', window=16, overlap=4,
                               max_mp=2., lens_mode='corrected', distortion='0,0,0,0,0')
    frame = dict(name='000000', frame=0, timestamp=None, width=12, height=8,
                 native_width=24, native_height=16, focal_px=24.)
    atomic_manifest(cache / 'depth_manifest.json', dict(signature=depth_signature(settings), frames=[frame]))
    seal_depth(previous)
    scripts = Path(__file__).parent
    jobs = tmp_path / 'jobs'
    subprocess.run([sys.executable, str(scripts / 'engine.py'), str(source), '--quality', 'direct',
                    '--sampling', 'surface', '--max-mp', '2', '--formats', 'PLY', '--point-budget', '60',
                    '--resume-depth', str(previous), '--output', str(jobs)], check=True, timeout=60)
    job = next(jobs.iterdir())
    before = {path: digest(path) for path in job.rglob('*') if path.is_file()}
    out = tmp_path / 'direct-uv0'
    subprocess.run([sys.executable, str(scripts / 'inspect_uv0.py'), '--direct-job', str(job),
                    '--output', str(out), '--preview-maps'], check=True, timeout=30)
    report = json.loads((out / 'report.json').read_text(encoding='utf-8'))
    assert report['rows'] == 60 and report['native_hw'] == [16, 24] and not report['F_ready']
    with np.load(out / report['observations'], allow_pickle=False) as observed:
        np.testing.assert_array_equal(observed['source_row'], np.arange(60))
        np.testing.assert_allclose(observed['native_xy_px'], observed['uv'] * 2 + .5)
        x, y = (observed['uv'] * 2 + 1).T
        np.testing.assert_array_equal(observed['native_rgb_nearest'], native[y, x])
        u, v = observed['uv'].T
        maps = report['preview_maps']
        assert all(digest(out / item['file']) == item['sha256'] for item in maps.values())
        with Image.open(out / maps['support']['file']) as image:
            support = np.asarray(image)
            assert np.count_nonzero(support) == 60 and np.all(support[v, u] == 255)
        with Image.open(out / maps['native_rgb']['file']) as image:
            np.testing.assert_array_equal(np.asarray(image)[v, u], native[y, x])
        with Image.open(out / maps['rgb_difference']['file']) as image:
            difference = np.rint(np.abs(observed['rgb'].astype(np.int16) - native[y, x]).mean(axis=1))
            np.testing.assert_array_equal(np.asarray(image)[v, u], difference)
    assert all(digest(path) == sha for path, sha in before.items())

    native_jobs = tmp_path / 'native-jobs'
    subprocess.run([sys.executable, str(scripts / 'engine.py'), str(source), '--quality', 'direct',
                    '--sampling', 'surface-native', '--max-mp', '2', '--formats', 'PLY', '--point-budget', '60',
                    '--resume-depth', str(job), '--output', str(native_jobs)], check=True, timeout=60)
    comparison = tmp_path / 'photo-comparison'
    comparison_report = compare_direct_photo(job, next(native_jobs.iterdir()), out, comparison,
                                             [('tissu', .75, .5)], size=12, backend=ReferenceRaster())
    crop = comparison_report['regions']['tissu']
    assert crop['box_xyxy'] == [12, 2, 24, 14] and crop['pixels'] > 0
    assert crop['surface']['pixels'] == crop['surface_native']['pixels'] == crop['pixels']
    assert all(digest(comparison / path) == sha for path, sha in comparison_report['outputs'].items())
    assert all(digest(path) == sha for path, sha in before.items())

    full = tmp_path / 'full-frame'
    comparison = compare_full_photo_texture(job, full, long_edge=20, backend=ReferenceRaster(),
                                            device='cpu', stripe_rows=8)
    assert comparison['render_hw'] == [13, 20] and comparison['texture_pixels'] > 0
    with Image.open(full / 'support.png') as image:
        mask = np.array(image) > 0
    with Image.open(full / 'sans_texture.png') as a, Image.open(full / 'avec_texture.png') as b:
        np.testing.assert_array_equal(np.array(a)[~mask], np.array(b)[~mask])
    assert all(digest(path) == sha for path, sha in before.items())

    with (job / 'cache' / '000000.native.png').open('ab') as stream:
        stream.write(b'changed after export')
    invalid = tmp_path / 'invalid-direct-uv0'
    with pytest.raises(ValueError, match='input seal mismatch'):
        run_direct_job(job, invalid)
    assert not invalid.exists()

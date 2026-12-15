import json

import numpy as np
from PIL import Image

from direct_gs import initialize, save
from metric_artifacts import atomic_manifest, record
from metric_integrity import digest
from pilot_sptx import render_patch, run
from pipeline import Cache
from refine_surface import write_candidate


def test_sptx_pilot_rereads_written_texture_and_preserves_input(tmp_path):
    folder = tmp_path / 'batch'
    job = folder / 'surface'
    cache = job / 'cache'
    cache.mkdir(parents=True)
    (job / 'PLY').mkdir()
    y, x = np.indices((80, 80))
    rgb = np.stack((x * 3, y * 3, (x + y) % 80 * 3), axis=-1).astype(np.uint8)
    Image.fromarray(rgb).save(cache / '000000.native.png')
    small = Image.fromarray(rgb).resize((40, 40))
    small.save(cache / '000000.png')
    Cache(job).commit('cache', ['000000.png', '000000.native.png'])
    depth = np.full((40, 40), 2., np.float32)
    f = 75.
    source = job / 'PLY' / '000000.ply'
    splats = initialize(depth, np.asarray(small), f, sampling='surface')
    save(source, *splats)
    refined = folder / 'refined.ply'
    write_candidate(source, refined, np.full((len(splats[0]), 3), .45))
    frame = dict(frame=0, name='000000', native_width=80, native_height=80)
    atomic_manifest(job / 'animation.json', dict(kind='image', quality='direct', sampling='surface', frames=[frame]))
    row = record(job, 0, '000000', depth, f, frame)
    atomic_manifest(job / 'metric_local.json', dict(frame='metric_camera_z_m', views=[row]))
    batch = folder / 'report.json'
    atomic_manifest(batch, dict(schema='sharp2.color_photo_batch/1', cases=[dict(decision='accepted',
                    source_ply=str(source), candidate_ply=str(refined), source_sha256=digest(source))]))
    old = {p: digest(p) for p in folder.rglob('*') if p.is_file()}
    out = tmp_path / 'pilot'
    result = run(batch, 1, out, (.5, .5), 16)
    assert result['rows'] > 0 and result['views'][0]['exact_texture_samples'] > 0
    assert result['reference_render_hw'] == [16, 16]
    assert [view['angle'] for view in result['views']] == [0, 15]
    assert 0 < result['views'][1]['projective_texture_alpha_share'] <= 1
    with Image.open(out / 'yaw_15_texture_share.png') as image:
        assert image.size == (16, 16) and np.asarray(image).max() == 255
    assert digest(out / 'runtime' / 'texture.sptx')
    with Image.open(out / 'preview.png') as image:
        assert image.size == (528, 76)
    enlarged = tmp_path / 'more-rays'
    enlarged_result = run(batch, 1, enlarged, (.5, .5), 16, render_size=32)
    assert enlarged_result['crop_xyxy'] == result['crop_xyxy']
    assert enlarged_result['reference_render_hw'] == [32, 32]
    assert enlarged_result['views'][0]['ray_surfel_samples'] > result['views'][0]['ray_surfel_samples']
    assert digest(out / 'runtime' / 'texture.sptx') == digest(enlarged / 'runtime' / 'texture.sptx')
    with Image.open(enlarged / 'preview.png') as image:
        assert image.size == (528, 108)
    master = json.loads((out / 'master.json').read_text(encoding='utf-8'))
    assert master['uv_sets']['UV1']['status'] == 'not_bound'
    assert {p: digest(p) for p in old} == old


def test_tiled_patch_matches_single_pass_for_both_camera_angles():
    from camera_contract import resize_crop
    from photo_uv_reference import render
    from scipy.spatial.transform import Rotation
    from test_photo_uv import scene

    data, mapping, rgb, native_core, depth, core, _ = scene()
    size = 16
    h, w = rgb.shape[:2]
    K = resize_crop(mapping['photo_K'], 1., 1., w // 2 - size // 2, h // 2 - size // 2)
    rgba = np.dstack((rgb, native_core.astype(np.uint8) * 255))
    z = np.where(core, depth, 0)
    for angle in (0, 15):
        V = np.eye(4)
        V[:3, :3] = Rotation.from_euler('y', angle, degrees=True).as_matrix()
        pivot = np.array([0., 0., 2.])
        V[:3, 3] = pivot - V[:3, :3] @ pivot
        reference, expected = render(data, mapping, rgb, native_core, z, core, K, (size, size),
                                     view=V, track_texture=True)
        actual, stats = render_patch(data, mapping, rgba, z, K, size, V, max_pairs=len(data['means']) * 25)
        assert stats['tile_side'] == 5
        for key in ('ray_surfel_samples', 'exact_texture_samples', 'affine_texture_samples'):
            assert expected[key] == stats[key]
        for key in ('flat', 'exact', 'affine'):
            np.testing.assert_array_equal(reference[key], actual[key])
        np.testing.assert_allclose(reference['alpha'], actual['alpha'], atol=1e-6, rtol=0)
        np.testing.assert_allclose(reference['texture_share'], actual['texture_share'], atol=1e-6, rtol=0)


def test_texture_share_excludes_fallback_color():
    from camera_contract import resize_crop
    from test_photo_uv import scene

    data, mapping, rgb, _, depth, core, _ = scene()
    size = 8
    h, w = rgb.shape[:2]
    K = resize_crop(mapping['photo_K'], 1., 1., w // 2 - size // 2, h // 2 - size // 2)
    rgba = np.dstack((rgb, np.zeros((h, w), dtype=np.uint8)))
    images, report = render_patch(data, mapping, rgba, np.where(core, depth, 0), K, size, np.eye(4))
    assert images['alpha'].any() and not images['texture_share'].any()
    assert report['exact_texture_samples'] == 0
    np.testing.assert_array_equal(images['flat'], images['exact'])


def test_crop_size_is_rejected_before_any_input_is_read(tmp_path):
    import pytest

    for size in (8, 193):
        with pytest.raises(ValueError, match="16 to 192"):
            run(tmp_path / "missing.json", 1, tmp_path / "out", (.5, .5), size)
    assert not (tmp_path / "out").exists()

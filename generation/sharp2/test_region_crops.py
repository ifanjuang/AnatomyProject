import json
from pathlib import Path

import numpy as np
import pytest

import region_crops as rc
from camera_contract import resize_crop


def smooth(n=64):
    y, x = np.mgrid[0:n, 0:n].astype(np.float64)
    g = (127 + 60 * np.sin(x / 9.) + 50 * np.cos(y / 11.)).clip(0, 255)
    return np.stack([g, g * .9, g * .8], -1).astype(np.uint8)


def test_transform_roundtrip_and_matches_camera_contract():
    f, i = rc.transform(10, 20, 3.)
    assert np.allclose(f @ i, np.eye(3))
    K = np.array([[500., 0, 320.], [0, 500., 240.], [0, 0, 1.]])
    # x' = s*(x-x0+.5)-.5 for a pixel centre
    assert np.isclose((f @ [14., 25., 1.])[0], 3 * (14 - 10 + .5) - .5)
    # the crop-then-scale intrinsics keep the principal-point mapping used by the transform
    kp = resize_crop(K, 3., 3., 10., 20.)
    assert np.isclose(kp[0, 2], f[0, 0] * K[0, 2] + f[0, 2])


def test_invalid_inputs_are_rejected():
    img = smooth()
    for args in [(-1, 0, 8, 8), (0, 0, 65, 8), (60, 60, 8, 8), (0, 0, 0, 8)]:
        with pytest.raises(ValueError):
            rc.crop(img, *args)
    with pytest.raises(ValueError):
        rc.transform(0, 0, 0)
    with pytest.raises(ValueError):
        rc.degrade(img, 3)  # 64 not a multiple of 3
    with pytest.raises(ValueError):
        rc.degrade(img, 1)
    with pytest.raises(ValueError):
        rc.upscale(img, 2, 'unknown')


def test_shapes_and_metrics():
    hd = smooth()
    lr = rc.degrade(hd, 4)
    assert lr.shape == (16, 16, 3)
    up = rc.upscale(lr, 4, 'lanczos')
    assert up.shape == hd.shape
    assert rc.psnr(hd, hd) == float('inf')
    assert rc.ssim(hd, hd) == pytest.approx(1.)
    assert rc.psnr(hd, np.clip(hd.astype(int) + 1, 0, 255).astype(np.uint8)) == pytest.approx(10 * np.log10(255. ** 2), abs=.5)


def test_smooth_content_prefers_smooth_kernels_over_nearest():
    hd = smooth()
    lr = rc.degrade(hd, 4)
    scores = {m: rc.psnr(hd, rc.upscale(lr, 4, m)) for m in rc.METHODS}
    assert scores['bicubic'] > scores['nearest'] and scores['lanczos'] > scores['nearest']


def test_jpeg_degradation_changes_pixels():
    hd = smooth()
    assert not np.array_equal(rc.degrade(hd, 2), rc.degrade(hd, 2, jpeg_quality=20))


def test_rank_tiles_is_deterministic_and_skips_flat_tiles():
    img = np.full((128, 128, 3), 128, np.uint8)
    img[:64, :64] = (np.random.default_rng(0).random((64, 64, 3)) * 200 + 20).astype(np.uint8)
    a = rc.rank_tiles(img, 64, 4)
    assert a == rc.rank_tiles(img, 64, 4)
    assert (a[0]['x0'], a[0]['y0']) == (0, 0)
    white = np.full((64, 64, 3), 255, np.uint8)
    assert rc.rank_tiles(white, 64, 4) == []


def test_large_crop_sheet_is_a_grid_and_manual_regions_are_used(tmp_path):
    import cv2
    src = tmp_path / 'a.png'
    cv2.imwrite(str(src), cv2.cvtColor(np.tile(smooth(), (12, 12, 1)), cv2.COLOR_RGB2BGR))  # 768x768
    rep = rc.run(src, tmp_path / 'o', factors=(4,), regions=[dict(x0=64, y0=32, size=704)])
    assert [(c['x0'], c['y0'], c['size']) for c in rep['crops']] == [(64, 32, 704)]
    sheet = cv2.imread(str(tmp_path / 'o' / 'crop00_x4_compare.png'))
    assert sheet.shape == (2 * (704 + 28), 3 * 704, 3)
    with pytest.raises(ValueError):
        rc.run(src, tmp_path / 'p', factors=(4,), regions=[dict(x0=200, y0=0, size=704)])  # outside image


def test_enlarge_writes_derived_png_with_transform_and_roundtrip(tmp_path):
    import cv2
    src = tmp_path / 'a.png'
    cv2.imwrite(str(src), cv2.cvtColor(np.tile(smooth(), (4, 4, 1)), cv2.COLOR_RGB2BGR))
    before = src.read_bytes()
    rep = rc.enlarge(src, tmp_path / 'e', dict(x0=16, y0=8, size=128), factor=4)
    assert src.read_bytes() == before
    assert rep['kind'] == 'derived_interpolated' and rep['output_size'] == [512, 512]
    assert cv2.imread(str(tmp_path / 'e' / 'enlarged_x4_lanczos.png')).shape == (512, 512, 3)
    assert np.allclose(np.array(rep['transform']) @ np.array(rep['inverse']), np.eye(3))
    assert rep['roundtrip']['psnr'] > 40  # smooth content: area-downscale returns the native crop
    assert str(tmp_path) not in (tmp_path / 'e' / 'report.json').read_text()


def test_run_writes_report_outside_repo_and_refuses_repo_output(tmp_path):
    import cv2
    src = tmp_path / 'in' / 'a.png'
    src.parent.mkdir()
    big = np.tile(smooth(), (4, 4, 1))
    cv2.imwrite(str(src), cv2.cvtColor(big, cv2.COLOR_RGB2BGR))
    before = src.read_bytes()
    rep = rc.run(src, tmp_path / 'out', tile=64, count=2, factors=(2, 4))
    assert src.read_bytes() == before  # source immutable
    assert rep['crops'][0]['kind'] == 'observed_native'
    assert all(r['kind'] == 'derived_interpolated' for r in rep['crops'][0]['results'])
    assert 'x4/lanczos' in rep['summary'] and (tmp_path / 'out' / 'report.json').exists()
    for name in ('overview.png', 'crop00_native.png', 'crop00_x2_compare.png', 'crop01_x4_compare.png'):
        assert (tmp_path / 'out' / name).stat().st_size > 0
    sheet = cv2.imread(str(tmp_path / 'out' / 'crop00_x4_compare.png'))
    assert sheet.shape[1] == 5 * 64 and sheet.shape[0] == 64 + 28  # 4 methods + truth, label bar
    assert str(tmp_path) not in (tmp_path / 'out' / 'report.json').read_text()
    with pytest.raises(FileExistsError):
        rc.run(src, tmp_path / 'out', tile=64, count=1)
    with pytest.raises(ValueError):
        rc.run(src, rc.Path(rc.__file__).parent / 'x', tile=64, count=1)


def _png(path, arr):
    path.parent.mkdir(parents=True, exist_ok=True)
    rc.write_png(path, arr)
    assert path.is_file()
    return path


def test_blend_detail_strength_zero_is_identity_and_adds_only_high_frequency():
    base = smooth(64)
    detail = (base.astype(int) + np.random.default_rng(0).integers(-20, 20, base.shape)).clip(0, 255).astype(np.uint8)
    assert np.array_equal(rc.blend_detail(base, detail, 0.0), base)
    out = rc.blend_detail(base, detail, 0.5)
    assert out.dtype == np.uint8 and out.shape == base.shape and not np.array_equal(out, base)
    # a flat detail layer has no high frequency, so the base is unchanged
    flat = np.full_like(base, 128)
    assert np.array_equal(rc.blend_detail(base, flat, 0.75), base)
    # stronger weight moves the result further from the base
    d1 = np.abs(rc.blend_detail(base, detail, 0.25).astype(int) - base).mean()
    d2 = np.abs(rc.blend_detail(base, detail, 0.75).astype(int) - base).mean()
    assert d2 > d1 > 0


def test_blend_detail_refuses_bad_inputs():
    a = smooth(32)
    with pytest.raises(ValueError):
        rc.blend_detail(a, smooth(48), 0.25)
    with pytest.raises(ValueError):
        rc.blend_detail(a, a, 1.5)
    with pytest.raises(ValueError):
        rc.blend_detail(a, a, 0.25, sigma=0)
    with pytest.raises(ValueError):
        rc.blend_detail(a[..., 0], a[..., 0], 0.25)


def test_compose_detail_writes_traced_derived_report_outside_repo(tmp_path):
    base = _png(tmp_path / 'in' / 'base.png', smooth(64))
    detail = _png(tmp_path / 'in' / 'detail.png', np.flipud(smooth(64)).copy())
    r = rc.compose_detail(base, detail, tmp_path / 'out', '4xNomos8kHAT-L-otf', 'kandinsky_imagesr_2_creativity0')
    assert r['kind'] == 'derived_sr' and r['strength'] == 0.25 and r['size'] == [64, 64]
    assert r['base_sha256'] == rc.sha256(base) and r['detail_sha256'] == rc.sha256(detail)
    saved = json.loads((tmp_path / 'out' / 'report.json').read_text(encoding='utf-8'))
    assert saved == r and (tmp_path / 'out' / 'blend.png').is_file()
    assert str(tmp_path) not in json.dumps(saved)  # no local path in the report


@pytest.mark.parametrize('base_m,detail_m,strength,match', [
    ('4xFaceUpSharpDAT', 'kandinsky_imagesr_2_creativity0', None, 'allowed'),
    ('kandinsky_imagesr_2_creativity0', 'kandinsky_imagesr_2_creativity0', None, 'allowed'),
    ('4xNomos8kHAT-L-otf', '4xFFHQDAT', None, 'allowed'),
    ('4xNomos8kHAT-L-otf', 'kandinsky_imagesr_2_creativity0', 0.9, 'strength'),
    ('4xNomos8kHAT-L-otf', 'kandinsky_imagesr_2_creativity0', 0, 'strength'),
])
def test_compose_detail_refuses_unlisted_methods_and_strengths(tmp_path, base_m, detail_m, strength, match):
    a = _png(tmp_path / 'in' / 'a.png', smooth(32))
    with pytest.raises(ValueError, match=match):
        rc.compose_detail(a, a, tmp_path / 'out', base_m, detail_m, strength)
    assert not (tmp_path / 'out').exists()


def test_compose_detail_refuses_repo_and_source_folder_outputs(tmp_path):
    a = _png(tmp_path / 'in' / 'a.png', smooth(32))
    with pytest.raises(ValueError):
        rc.compose_detail(a, a, tmp_path / 'in', '4xNomos8kHAT-L-otf', 'kandinsky_imagesr_2_creativity0')
    repo = Path(rc.__file__).resolve().parents[2]
    with pytest.raises(ValueError):
        rc.compose_detail(a, a, repo / 'blend_out', '4xNomos8kHAT-L-otf', 'kandinsky_imagesr_2_creativity0')
    assert not (repo / 'blend_out').exists()

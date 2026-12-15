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
    assert str(tmp_path) not in (tmp_path / 'out' / 'report.json').read_text()
    with pytest.raises(FileExistsError):
        rc.run(src, tmp_path / 'out', tile=64, count=1)
    with pytest.raises(ValueError):
        rc.run(src, rc.Path(rc.__file__).parent / 'x', tile=64, count=1)

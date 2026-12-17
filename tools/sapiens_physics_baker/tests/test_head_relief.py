import numpy as np
import pytest

from sphysics.workers import head_relief as hr


def grid(nx=21, ny=21, z=0.5):
    """Synthetic front-facing surface patch: a bump in front of a camera at the origin."""
    xs, ys = np.meshgrid(np.linspace(-.05, .05, nx), np.linspace(-.05, .05, ny))
    zz = z - .01 * np.exp(-(xs ** 2 + ys ** 2) / .0004)
    v = np.stack([xs.ravel(), ys.ravel(), zz.ravel()], 1)
    f = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            f += [[a, a + 1, a + nx], [a + 1, a + nx + 1, a + nx]]
    return v, np.array(f)


def test_laplacian_rows_sum_to_zero():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    assert np.allclose(np.asarray(lap.sum(1)).ravel(), 0)
    with pytest.raises(ValueError):
        hr.mesh_laplacian(f, 10)


def test_ray_relief_keeps_projection():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    res = np.full(len(v), .004)
    out, dz = hr.ray_relief(v, res, np.ones(len(v), bool), lap)
    assert np.allclose(out[:, :2] / out[:, 2:], v[:, :2] / v[:, 2:])
    assert np.allclose(out[:, 2] - v[:, 2], dz)
    assert np.median(dz) == pytest.approx(.004, abs=2e-4)


def test_ray_relief_zero_and_clip_and_strength():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    out, dz = hr.ray_relief(v, np.zeros(len(v)), np.ones(len(v), bool), lap)
    assert np.allclose(out, v) and not dz.any()
    _, dz = hr.ray_relief(v, np.full(len(v), .1), np.ones(len(v), bool), lap, clip=.01)
    assert np.abs(dz).max() <= .01 + 1e-12
    _, dz_half = hr.ray_relief(v, np.full(len(v), .004), np.ones(len(v), bool), lap, strength=.5)
    _, dz_full = hr.ray_relief(v, np.full(len(v), .004), np.ones(len(v), bool), lap)
    assert np.allclose(dz_half, dz_full / 2)


def test_unmeasured_vertices_follow_smoothly():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    m = np.ones(len(v), bool); m[::3] = False
    _, dz = hr.ray_relief(v, np.full(len(v), .003), m, lap)
    assert np.abs(dz[~m] - .003).max() < 5e-4


def test_eye_block_moves_as_one():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    centre = np.argmin(np.linalg.norm(v[:, :2], axis=1))
    ball = np.where(np.linalg.norm(v[:, :2] - v[centre, :2], axis=1) < .006)[0]
    region = np.where(np.linalg.norm(v[:, :2] - v[centre, :2], axis=1) < .02)[0]
    blocks = hr.eye_blocks(v, [ball], [region])
    res = .004 * (v[:, 0] > 0)
    _, dz = hr.ray_relief(v, res, np.ones(len(v), bool), lap, blocks=blocks)
    assert np.ptp(dz[blocks[0][1]]) < 1e-12


def test_ray_relief_rejects_bad_input():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    with pytest.raises(ValueError):
        hr.ray_relief(v * [1, 1, -1], np.zeros(len(v)), np.ones(len(v), bool), lap)
    with pytest.raises(ValueError):
        hr.ray_relief(v, np.zeros(3), np.ones(len(v), bool), lap)


def test_median_rejects_outlier_zone_without_step():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    n = len(v)
    zone = np.where(v[:, 0] > .02)[0]
    good = np.zeros((n, 3)); good[:, 2] = .002
    bad = good.copy(); bad[zone, 2] = .012
    rs = np.stack([good, good + 1e-5, good - 1e-5, bad])
    med, rep = hr.median_relief(rs, {"cheek": zone, "rest": np.setdiff1d(np.arange(n), zone)}, lap)
    assert [3, "cheek"] in rep["rejected"]
    assert np.abs(med[:, 2] - .002).max() < 2e-4


def test_median_needs_three_photos_to_reject():
    v, f = grid()
    lap = hr.mesh_laplacian(f, len(v))
    rs = np.zeros((2, len(v), 3)); rs[1, :, 2] = .01
    med, rep = hr.median_relief(rs, {"all": np.arange(len(v))}, lap)
    assert rep["rejected"] == [] and np.allclose(med[:, 2], .005)

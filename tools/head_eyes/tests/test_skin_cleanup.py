import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skin_cleanup import even_skin, fade_relief, fill_from_neighbours, fuse_detail, radial_strokes  # noqa: E402


def test_lash_is_found_and_fold_is_kept():
    y, x = np.mgrid[:120, :120] - 60.0
    radius = np.hypot(x, y)
    distance = np.clip(radius - 15, 0, None)
    lash = (np.abs(x) < 1.2) & (y < -20) & (y > -45)
    fold = (np.abs(radius - 35) < 1.2) & (y > 10)
    mask = radial_strokes(np.where(lash | fold, -0.5, 0.0), distance)
    assert mask[lash].mean() > 0.8
    assert mask[fold].mean() < 0.1


def test_fill_uses_only_valid_skin():
    image = np.full((60, 60, 3), 100.0)
    valid = np.ones((60, 60), bool)
    valid[:, 45:] = False
    image[~valid] = 0
    mask = np.zeros_like(valid)
    mask[25:35, 38:44] = True
    image[mask] = 10
    result = fill_from_neighbours(image, mask, valid)
    assert np.allclose(result[mask], 100)
    assert np.array_equal(result[~mask], image[~mask])


def test_relief_has_no_step_at_the_edge():
    normal = np.zeros((40, 80, 3))
    normal[:] = [0.6, 0, 0.8]
    seen = np.zeros((40, 80), bool)
    seen[:, :50] = True
    normal[~seen] = [0, 0, 1]
    result = fade_relief(normal, seen, 20)
    assert np.abs(np.diff(result[20, :, 0])).max() < 0.08
    assert np.allclose(result[20, 5], [0.6, 0, 0.8])
    assert np.allclose(np.linalg.norm(result, axis=-1), 1)


def test_photo_border_leaves_no_line():
    left, right = np.full((60, 120, 3), 0.6), np.full((60, 120, 3), 0.2)
    weight = np.zeros((60, 120))
    weight[:, :70] = 1
    detail = fuse_detail([left, right], [weight, np.fliplr(weight)])
    assert np.abs(detail - 1).max() < 1e-6


def test_one_sided_shadow_is_reduced_and_average_kept():
    side = np.tile(np.linspace(-0.3, 0.3, 41)[None, :, None], (5, 1, 3))
    result = even_skin(side, side[:, ::-1])
    assert np.ptp(result) < 0.2 * np.ptp(side)
    assert np.isclose(np.median(result), np.median(side), atol=0.01)

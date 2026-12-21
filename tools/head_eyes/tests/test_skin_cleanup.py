import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skin_cleanup import fade_relief, fill_from_neighbours, radial_strokes  # noqa: E402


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

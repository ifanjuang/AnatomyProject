import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from iris_detail import add_fibres, detail_map, on_globe, round_pupil, white_tint

SIZE, RADIUS = 401, 150
Y, X = np.mgrid[:SIZE, :SIZE] - (SIZE - 1) / 2
R = np.hypot(X, Y) / RADIUS


def eye(colour=(0.12, 0.09, 0.05)):
    image = np.full((SIZE, SIZE, 3), 0.4)
    image[R < 1] = colour
    return image


def test_fibres_keep_mean_colour_and_white():
    image = eye()
    result = add_fibres(image, RADIUS, 5)
    ring = (R > 0.5) & (R < 0.9)
    np.testing.assert_allclose(result[ring].mean(0), image[ring].mean(0), rtol=0.05)
    assert result[ring].mean(-1).std() > 0.1 * image[ring].mean()
    np.testing.assert_array_equal(result[R > 1.04], image[R > 1.04])


def test_pattern_depends_only_on_seed_and_closes():
    first = detail_map(5).copy()
    detail_map.cache_clear()
    np.testing.assert_array_equal(first, detail_map(5))
    assert np.abs(first - detail_map(6)).mean() > 0.05
    seam = np.abs(first[:, 0] - first[:, -1]).mean()
    assert seam < 3 * np.abs(np.diff(first, axis=1)).mean()


def test_off_centre_pupil_and_reflection_become_a_disc():
    image = eye()
    image[np.hypot(X - 25, Y + 10) < 45] = 0.002
    image[np.hypot(X + 20, Y + 20) < 12] = 0.95
    result = round_pupil(image, RADIUS).mean(-1)
    assert result[R < 0.27].max() < 0.01
    ring = result[(R > 0.38) & (R < 0.5)]
    assert np.ptp(ring) < 0.02


def test_two_tone_iris_keeps_its_sides():
    image = eye()
    image[(R < 1) & (X > 0)] = (0.20, 0.06, 0.02)
    result = round_pupil(image, RADIUS)
    ring = (R > 0.4) & (R < 0.5)
    assert result[ring & (X > 40), 0].mean() > result[ring & (X < -40), 0].mean() + 0.05


def test_white_is_never_blue():
    neutral = [0.43, 0.41, 0.395]
    for seen in ([0.3, 0.3, 0.4], [0.4, 0.33, 0.27], [0.2, 0.2, 0.2]):
        tint = white_tint(seen, neutral)
        assert np.isclose(tint.mean(), 1)
        assert tint[0] > tint[2]


def test_sheet_points_reach_the_globe_along_the_view():
    centre, view = np.array([0.01, 0.0, 0.1]), np.array([0.2, 0.1, 1.0])
    gaze = centre + 0.012 * view / np.linalg.norm(view)
    sheet = gaze + np.array([[0.001], [0.003]]) * view
    np.testing.assert_allclose(on_globe(sheet, centre, 0.012, view), np.stack([gaze, gaze]), atol=1e-9)
    missed = on_globe(np.array([[0.05, 0.0, 0.12]]), centre, 0.012, view)
    assert np.isfinite(missed).all()

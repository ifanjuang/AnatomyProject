import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rest_gaze import centre_globes, gaze_direction, lid_aspect, opening_view, sphere_normals, two_tone  # noqa: E402

RADIUS = 0.0124


def axis(yaw):
    return np.array([np.sin(np.radians(yaw)), 0, np.cos(np.radians(yaw))])


def test_nearly_closed_photo_does_not_set_the_opening():
    lids = lambda h: lid_aspect([[0, 0], [15, -h], [30, 0]], [[15, h / 2]])
    assert np.isclose(lids(6), 0.3)
    assert opening_view([lids(6), lids(8)], 0) == 0
    assert opening_view([lids(1), lids(8)], 0) == 1
    assert opening_view([lids(1), lids(2)], 0) is None


def test_gaze_puts_the_iris_on_its_pixel():
    k, centre = np.array([[1500.0, 0, 500], [0, 1500, 400], [0, 0, 1]]), np.array([0.03, -0.02, 0.6])
    pixel = (k @ centre)[:2] / centre[2] + [6, -4]
    point = centre + RADIUS * gaze_direction(pixel, k, centre, RADIUS)
    assert np.allclose((k @ point)[:2] / point[2], pixel)
    assert point[2] < centre[2]
    assert gaze_direction(pixel + 500, k, centre, RADIUS) is None


def test_wide_gaze_gap_becomes_a_small_globe_shift():
    left, right = centre_globes(axis(26), axis(12), RADIUS)
    assert left[0] > 0 > right[0]
    assert max(np.linalg.norm(left), np.linalg.norm(right)) <= 0.0016 + 1e-9
    assert np.allclose(centre_globes(axis(3), axis(1), RADIUS), 0)


def test_raised_rim_is_shaded_like_the_globe():
    x, y = np.meshgrid(np.linspace(-0.008, 0.008, 41), np.linspace(-0.004, 0.004, 21))
    globe = np.stack([x, y, np.sqrt(RADIUS**2 - x**2 - y**2)], -1)
    sheet = globe + np.where(np.abs(y) > 0.003, 0.0008, 0)[..., None] * [0, 0, 1]
    normals = sphere_normals(sheet, globe[6:15].reshape(-1, 3))
    assert (normals * globe / RADIUS).sum(-1).min() > 0.995


def test_two_tone_iris():
    # green and brown: colour shares measured on a real two-tone iris
    green, brown, dark = [0.115, 0.112, 0.102], [0.066, 0.011, 0.002], [0.012, 0.006, 0.005]
    assert two_tone([green, green, brown, brown], 0.41) == 1
    assert two_tone([green, np.multiply(green, 0.9)], 0.41) == 0
    assert two_tone([dark, [0.008, 0.008, 0.008]], 0.41) == 0
    lit, warm = [0.20, 0.17, 0.13], [0.32, 0.14, 0.04]  # one-colour iris in a warm, blurred portrait
    assert two_tone([lit, warm], 0.41) == 0

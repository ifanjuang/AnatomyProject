import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from photo_blend import blend_photo, orient_faces  # noqa: E402


def scene():
    y, x = np.mgrid[:240, :240]
    base = np.full((240, 240, 3), (190.0, 150, 130))
    light = 0.7 + 0.5 * x / 240  # the photo is lit from one side
    seen = (np.abs(x - 120) < 60) & (np.abs(y - 120) < 80)
    return base * light[..., None] * [1.05, 0.95, 0.9], seen, base


def step(image, column):
    return np.abs(image[120, column + 4] - image[120, column - 4]).max()


def test_border_has_no_seam_where_a_global_gain_leaves_one():
    photo, seen, base = scene()
    gain = np.median(photo[seen] / base[seen], axis=0)
    pasted = np.where(seen[..., None], photo, base * gain)
    blended = blend_photo(photo, seen, base)
    for column in (61, 179):
        assert step(pasted, column) > 15
        assert step(blended, column) < 8


def test_photo_is_kept_inside_and_pixels_never_seen_do_not_leak():
    photo, seen, base = scene()
    photo = np.where(seen[..., None], photo, 0)
    blended = blend_photo(photo, seen, base)
    assert np.allclose(blended[120, 120], photo[120, 120], atol=1)
    assert blended.min() > 60


def test_small_islands_and_empty_masks_are_ignored():
    photo, seen, base = scene()
    noisy, mask = photo.copy(), seen.copy()
    noisy[5:25, 5:25], mask[5:25, 5:25] = 0, True
    assert np.allclose(blend_photo(noisy, mask, base), blend_photo(photo, seen, base))
    assert np.array_equal(blend_photo(photo, np.zeros_like(seen), base), base)


def test_mirrored_triangles_are_turned_to_their_normals():
    points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    normals = np.tile([0.0, 0, 1], (3, 1))
    faces = orient_faces(points, normals, [[0, 1, 2], [2, 1, 0]])
    assert (np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]])[:, 2] > 0).all()

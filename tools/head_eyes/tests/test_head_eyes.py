import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eye_check  # noqa: E402
import eyelid_fit  # noqa: E402
import metahuman_likeness as likeness  # noqa: E402
from landmark_refine import refine_landmarks  # noqa: E402


def dots_image(points, size=600):
    """One grey level per landmark, so that the toy detector can find each of them back."""
    image = np.zeros((size, size), np.uint8)
    for k, p in enumerate(points):
        cv2.circle(image, tuple(np.round(p).astype(int)), 7, 60 + 30 * k, -1)
    return image


def detect_dots(crop, count):
    found = []
    for k in range(count):
        mask = cv2.erode((np.abs(crop.astype(int) - (60 + 30 * k)) <= 4).astype(np.uint8), np.ones((3, 3)))
        if mask.sum() < 4:
            return None
        found.append([m.mean() for m in np.nonzero(mask)[::-1]])
    return np.array(found)


def test_refine_recovers_shifted_landmarks():
    truth = np.array([[220, 260], [380, 280], [300, 340], [250, 400], [350, 410]], float)
    refined, report = refine_landmarks(dots_image(truth), truth + [6, -9], lambda c: detect_dots(c, 5), eyes=(0, 1))
    assert report["refined"] and report["shift_pct"] > 5
    assert np.abs(refined - truth).max() < 1


def test_refine_keeps_initial_when_detector_fails():
    points = np.array([[10, 10], [50, 12], [30, 40]], float)
    refined, report = refine_landmarks(np.zeros((80, 80), np.uint8), points, lambda c: None, eyes=(0, 1))
    assert not report["refined"] and np.array_equal(refined, points)


def view(points, offset, angle, noise=0.0):
    c, s = np.cos(angle), np.sin(angle)
    turn = np.array([[c, 0, s], [0, -1, 0], [s, 0, -c]])
    camera = np.array([[3000, 0, 500], [0, 3000, 500], [0, 0, 1.0]])
    place = lambda p: p @ turn.T + [0, 0, 1.2]
    pixel = lambda p: (p @ camera.T)[:, :2] / (p @ camera.T)[:, 2:]
    return {"error": pixel(place(points + offset)) - pixel(place(points)) + noise, "eye_distance": 220.0, "weight": 1.0,
            "jacobian": eyelid_fit.projection_jacobian(place(points), camera, turn)}


def test_offsets_are_shared_and_one_bad_photo_is_ignored():
    points = np.array([[-0.03, 0, 0.09], [0.03, 0.002, 0.09], [0.0, 0.004, 0.1]])
    offset = np.array([0.0006, 0.0015, 0.0])
    good = [view(points, offset, a) for a in (-0.3, 0.0, 0.25)]
    solved = eyelid_fit.solve_offsets(good, prior=(1e-3, 1e-3, 1.0))
    assert np.abs(solved[:, :2] - offset[:2]).max() < 1e-4
    mixed = eyelid_fit.solve_offsets(good + [view(points, offset, 0.1, noise=40.0)], prior=(1e-3, 1e-3, 1.0))
    assert np.abs(mixed[:, :2] - offset[:2]).max() < 6e-4
    assert np.linalg.norm(eyelid_fit.solve_offsets(good, prior=(1e-3, 1e-3, 1.0), max_offset=0.001), axis=1).max() <= 0.001 + 1e-9


def test_outlier_view_is_dropped_but_never_the_main_photo():
    points = np.array([[-0.03, 0, 0.09], [0.03, 0.002, 0.09], [0.0, 0.004, 0.1]])
    offset = np.array([0.0006, 0.0015, 0.0])
    views = [view(points, offset, a) for a in (-0.3, 0.0, 0.25)] + [view(points, offset, 0.1, noise=40.0)]
    assert eyelid_fit.select_views(views, main=0) == [0, 1, 2]
    assert eyelid_fit.select_views(views, main=3) == [0, 1, 2, 3]


def test_strength_is_full_when_views_agree_and_low_when_one_gets_worse():
    points = np.array([[-0.03, 0, 0.09], [0.03, 0.002, 0.09], [0.0, 0.004, 0.1]])
    offset = np.array([0.0, 0.002, 0.0])
    same = [view(points, offset, a) for a in (-0.2, 0.2)]
    field = np.tile(offset, (3, 1))
    assert eyelid_fit.choose_strength(same, field) == 1
    opposite = [view(points, offset, 0.0), view(points, -offset, 0.0)]
    assert eyelid_fit.choose_strength(opposite, field) < 0.5


def test_field_carries_landmarks_and_leaves_fixed_vertices():
    n = 9
    grid = np.arange(n * n).reshape(n, n)
    quad = np.stack([grid[:-1, :-1], grid[1:, :-1], grid[1:, 1:], grid[:-1, 1:]], -1).reshape(-1, 4)
    faces = np.concatenate([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]])
    free = np.zeros((n, n), bool)
    free[1:-1, 1:-1] = True
    middle = int(np.flatnonzero((faces == grid[4, 4]).any(1))[0])
    weights = (faces[middle] == grid[4, 4]).astype(float)
    field = eyelid_fit.smooth_field(n * n, faces, free.ravel(), [middle], [weights], np.array([[0.001, 0, 0]]), hold=1e3)
    assert field[grid[4, 4], 0] == pytest.approx(0.001, rel=0.02)
    assert not field[~free.ravel()].any()


def test_lids_keep_their_distance_to_the_globe():
    before = np.array([[0, 0, 0.012], [0, 0, 0.05]])
    after = before + [0, 0.002, 0]
    out = eyelid_fit.slide_on_globe(before, after, np.zeros(3), np.zeros(3))
    assert np.linalg.norm(out[0]) == pytest.approx(0.012)
    assert np.allclose(out[1], after[1])


def face(iris=(60, 90, 110), brow=(90, 60, 45), left_drop=0.0, narrow=0.0, exposure=1.0):
    size = 700
    points = np.zeros((478, 2))
    image = np.full((size, size, 3), (205, 165, 140), np.uint8)
    for side, x, sign in (("right", 220, -1), ("left", 480, 1)):
        outer = np.array([x + sign * 60, 300 + (left_drop if side == "left" else 0)])
        inner = np.array([x - sign * (60 - narrow), 312])
        t = np.linspace(0, 1, 9)[:, None]
        base, arch = outer * (1 - t) + inner * t, np.sin(np.pi * t) * [[0, 1]]
        points[eye_check.UPPER[side]], points[eye_check.LOWER[side]] = base - 24 * arch, base + 18 * arch
        contour = np.concatenate([base - 24 * arch, (base + 18 * arch)[::-1]])
        cv2.fillPoly(image, [np.round(contour).astype(np.int32)], (215, 210, 205))
        k = eye_check.IRIS[side]
        points[k] = [x, 304]
        points[k + 1:k + 5] = points[k] + 18 * np.array([[1, 0], [0, 1], [-1, 0], [0, -1]])
        cv2.circle(image, (x, 304), 18, iris, -1)
        box = np.array([[x - 60, 200], [x - 20, 192], [x + 20, 192], [x + 60, 200], [x + 60, 214], [x + 20, 210], [x - 20, 210], [x - 60, 214]])
        points[eye_check.BROW[side]] = np.concatenate([box, box[:2]])
        cv2.fillPoly(image, [box.astype(np.int32)], brow)
    light = (image / 255.0) ** 2.2 * exposure
    return np.round(255 * np.clip(light, 0, 1) ** (1 / 2.2)).astype(np.uint8), points


def alerts(render):
    return {(side, name) for side, name, _ in eye_check.compare(eye_check.measure(*face()), eye_check.measure(*render))[1]}


def test_same_face_passes_even_darker():
    assert alerts(face()) == set()
    assert alerts(face(exposure=0.6)) == set()


def test_short_or_tilted_eye_is_reported():
    assert {("right", "width_pct"), ("left", "width_pct")} <= alerts(face(narrow=30))
    assert ("left", "tilt_deg") in alerts(face(left_drop=14))


def test_wrong_iris_and_brow_colours_are_reported():
    found = alerts(face(iris=(35, 40, 45), brow=(25, 25, 25)))
    assert {("left", "iris_tone_pct"), ("right", "iris_tone_pct"), ("left", "brow_tone_pct")} <= found


def test_brow_behind_hair_is_not_judged():
    image, points = face()
    hull = cv2.convexHull(points[eye_check.BROW["left"]].astype(np.float32)).astype(np.int32)
    cv2.fillPoly(image, [hull], (12, 9, 8))
    photo = eye_check.measure(image, points)
    assert photo["left"]["brow_hidden"] and not photo["right"]["brow_hidden"]
    assert "brow_tone_pct" not in eye_check.compare(photo, eye_check.measure(*face()))[0]["left"]


def test_skin_over_the_eye_corner_is_measured():
    opening = np.zeros((40, 100), bool)
    opening[10:30, 10:90] = True
    eye = opening.copy()
    eye[:, 70:] = False
    assert eye_check.hidden_opening(eye, opening) == pytest.approx(25)
    assert eye_check.hidden_opening(opening, opening) == 0
    with pytest.raises(ValueError):
        eye_check.hidden_opening(eye, np.zeros_like(opening))


@pytest.fixture
def likeness_view(tmp_path):
    image, points = face()
    mouth_indices = list(likeness.REGIONS["mouth"])
    mouth_angles = np.linspace(0, 2 * np.pi, len(mouth_indices), endpoint=False)
    points[mouth_indices] = 350 + np.c_[40 * np.cos(mouth_angles), 10 * np.sin(mouth_angles)]
    assert cv2.imwrite(str(tmp_path / "face.png"), cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
    view = {"id": "front", "eye_appearance": True}
    for stage, offset in (("photo", 0), ("source", 3), ("metahuman", 12)):
        shifted = points.copy()
        shifted[mouth_indices] += [0, offset]
        np.save(tmp_path / f"{stage}.npy", shifted)
        view[stage] = {"pose": "same", "camera": "front", "image": "face.png", "landmarks": f"{stage}.npy"}
    return view


def test_likeness_separates_photo_error_transfer_and_eye_occlusion(tmp_path, likeness_view):
    opening = np.zeros((700, 700), bool)
    opening[280:320, 160:280] = True
    visible = opening.copy()
    visible[:, 250:] = False
    np.save(tmp_path / "opening.npy", opening)
    np.save(tmp_path / "visible.npy", visible)
    likeness_view["metahuman"]["eye_masks"] = {"right": {"visible": "visible.npy", "opening": "opening.npy"}}
    manifest = tmp_path / "views.json"
    manifest.write_text(json.dumps({"views": [likeness_view]}), encoding="utf-8")
    out = tmp_path / "out"
    report = likeness.evaluate(manifest, out)
    view = report["views"][0]
    pairs = view["pairs"]
    for name, distance in (("photo_to_source", 3), ("photo_to_metahuman", 12), ("source_to_metahuman", 9)):
        assert pairs[name]["regions"]["mouth"]["median_px"] == distance
        assert pairs[name]["eyes"]["alerts"] == []
    assert view["stages"]["metahuman"]["hidden_opening_pct"]["right"] == pytest.approx(25)
    assert not report["rig_qualified"]
    assert cv2.imread(str(out / view["preview"])).shape[:2] == (682, 1920)
    with pytest.raises(FileExistsError):
        likeness.evaluate(manifest, out)


def test_likeness_does_not_score_unmatched_poses_or_hidden_landmarks(tmp_path, likeness_view):
    likeness_view["photo"]["pose"] = "photographed_expression"
    mask = np.ones(478, bool)
    mask[list(likeness.REGIONS["eye_left"])] = False
    np.save(tmp_path / "visibility.npy", mask)
    likeness_view["metahuman"]["visible"] = "visibility.npy"
    result, _ = likeness.compare_view(likeness_view, tmp_path)
    pairs = result["pairs"]
    assert pairs["photo_to_source"] == {"status": "different_pose"}
    transfer = pairs["source_to_metahuman"]
    assert transfer["regions"]["eye_left"]["compared_landmarks"] == 0
    assert "median_px" not in transfer["regions"]["eye_left"]
    assert transfer["eyes"] == {"status": "unavailable"}
    likeness_view["metahuman"]["camera"] = "unmatched_profile"
    result, _ = likeness.compare_view(likeness_view, tmp_path)
    assert result["pairs"]["source_to_metahuman"] == {"status": "different_camera"}

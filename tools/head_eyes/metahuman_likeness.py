"""Compare a photo, a corrected head and a MetaHuman render in matched views."""

import argparse
import json
from pathlib import Path
import tempfile

import cv2
import numpy as np

from eye_check import BROW, IRIS, LOWER, UPPER, compare, hidden_opening, measure


REGIONS = {
    **{f"eye_{side}": tuple(dict.fromkeys(UPPER[side] + LOWER[side])) for side in UPPER},
    "nose_bridge": (168, 6, 197, 195),
    "nose_tip_and_alae": (1, 2, 98, 327),
    "mouth": (61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91),
    "jaw_and_chin": (172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397),
    "face_outline": (10, 109, 67, 103, 54, 127, 234, 93, 132, 172, 152, 397, 361, 323, 454, 356, 284, 332, 297, 338),
}
STAGES = ("photo", "source", "metahuman")
PAIRS = (("photo", "source"), ("photo", "metahuman"), ("source", "metahuman"))
EYE_IDS = np.unique([point for side in UPPER for point in
                     UPPER[side] + LOWER[side] + BROW[side] + list(range(IRIS[side], IRIS[side] + 5))])


def _read_stage(entry, root):
    flags = cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
    image = cv2.imdecode(np.frombuffer((root / entry["image"]).read_bytes(), np.uint8), flags)
    if image is None:
        raise ValueError(f"Unreadable image: {entry['image']}")
    landmarks = np.load(root / entry["landmarks"], allow_pickle=False)
    if landmarks.shape != (478, 2) or not np.isfinite(landmarks).all():
        raise ValueError("Expected 478 finite MediaPipe landmarks as pixel XY coordinates")
    height, width = image.shape[:2]
    visible = ((landmarks >= 0) & (landmarks < [width, height])).all(axis=1)
    if "visible" in entry:
        mask = np.load(root / entry["visible"], allow_pickle=False)
        if mask.shape != (478,) or mask.dtype != np.bool_:
            raise ValueError("Expected a boolean visibility array with 478 entries")
        visible &= mask
    pose, camera = entry["pose"], entry["camera"]
    if not all(isinstance(value, str) and value.strip() for value in (pose, camera)):
        raise ValueError("Each stage requires explicit pose and camera identifiers")
    return image, landmarks.astype(np.float64), visible, pose, camera


def _occlusion(entry, root, shape):
    result = {}
    for side, paths in entry.get("eye_masks", {}).items():
        if side not in UPPER:
            raise ValueError(f"Unknown eye side: {side}")
        visible, opening = (np.load(root / paths[key], allow_pickle=False) for key in ("visible", "opening"))
        if any(mask.shape != shape or mask.dtype != np.bool_ for mask in (visible, opening)):
            raise ValueError("Eye depth masks must be boolean and match the image dimensions")
        result[side] = hidden_opening(visible, opening)
    return result


def _eye_measurement(image, points, visible):
    if not visible[EYE_IDS].all() or np.linalg.norm(points[33] - points[263]) < 1:
        return None
    # Off-screen or degenerate eye masks cannot produce reliable exposure ratios.
    with np.errstate(divide="ignore", invalid="ignore"):
        try:
            report = measure(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), points)
        except (ValueError, IndexError, cv2.error):
            return None
    for data in report.values():
        if min(data["width"], data["height"]) <= 0 or any(not np.isfinite(v).all() for v in data.values()):
            return None
    return report


def compare_view(view, root):
    stages = {name: _read_stage(view[name], root) for name in STAGES}
    if len({stage[0].shape for stage in stages.values()}) != 1:
        raise ValueError("A view requires the same image dimensions for all three stages")
    eye_metrics = {}
    use_eye_appearance = view.get("eye_appearance", False)
    if not isinstance(use_eye_appearance, bool):
        raise ValueError("eye_appearance must be a boolean")
    if use_eye_appearance:
        eye_metrics = {name: _eye_measurement(*stage[:3]) for name, stage in stages.items()}
    photo_points, photo_seen = stages["photo"][1:3]
    photo_scale = float(np.linalg.norm(photo_points[33] - photo_points[263]))
    scale_available = photo_seen[[33, 263]].all() and photo_scale >= 1
    pairs = {}
    for reference, candidate in PAIRS:
        _, before, seen_before, pose_before, camera_before = stages[reference]
        _, after, seen_after, pose_after, camera_after = stages[candidate]
        pair = pairs[f"{reference}_to_{candidate}"] = {}
        if camera_before != camera_after or pose_before != pose_after:
            pair["status"] = "different_camera" if camera_before != camera_after else "different_pose"
            continue
        pair.update(status="measured", regions={})
        for region, indices in REGIONS.items():
            indices = np.asarray(indices)
            shared = indices[seen_before[indices] & seen_after[indices]]
            result = pair["regions"][region] = {"compared_landmarks": int(shared.size), "region_landmarks": int(indices.size)}
            if shared.size < 2 or not (np.any(np.ptp(before[shared], axis=0)) and np.any(np.ptp(after[shared], axis=0))):
                continue
            distances = np.linalg.norm(after[shared] - before[shared], axis=1)
            median, p95 = (float(value) for value in np.quantile(distances, [.5, .95]))
            result.update(median_px=median, p95_px=p95)
            if scale_available and camera_before == stages["photo"][4]:
                result.update(median_pct_photo_outer_corners=100 * median / photo_scale,
                              p95_pct_photo_outer_corners=100 * p95 / photo_scale)
        if eye_metrics:
            first, second = eye_metrics[reference], eye_metrics[candidate]
            if first is None or second is None:
                pair["eyes"] = {"status": "unavailable"}
            else:
                gaps, alerts = compare(first, second)
                pair["eyes"] = {"status": "measured", "signed_gaps": gaps, "alerts": alerts}
        if not any("median_px" in result for result in pair["regions"].values()):
            pair["status"] = "insufficient_regional_landmarks"
    stage_reports = {}
    for name, (image, _, _, pose, camera) in stages.items():
        stage_reports[name] = {"pose": pose, "camera": camera}
        occlusion = _occlusion(view[name], root, image.shape[:2])
        if occlusion:
            stage_reports[name]["hidden_opening_pct"] = occlusion
    return {"id": view["id"], "stages": stage_reports, "pairs": pairs}, stages


def _preview(stages):
    height, width = stages["photo"][0].shape[:2]
    ratio = min(1., 640 / max(height, width))
    panels = []
    for name in STAGES:
        image, _, _, pose, camera = stages[name]
        panel = cv2.resize(image, (max(1, round(width * ratio)), max(1, round(height * ratio))), interpolation=cv2.INTER_AREA)
        panel = cv2.copyMakeBorder(panel, 42, 0, 0, 0, cv2.BORDER_CONSTANT, value=(24, 24, 24))
        cv2.putText(panel, f"{name} | {pose} | {camera}", (8, 27), cv2.FONT_HERSHEY_SIMPLEX, .55,
                    (245, 245, 245), 1, cv2.LINE_AA)
        panels.append(panel)
    return np.concatenate(panels, axis=1)


def evaluate(manifest, out):
    manifest, out = Path(manifest), Path(out)
    views = json.loads(manifest.read_text(encoding="utf-8-sig"))["views"]
    ids = [view["id"] for view in views]
    if not views or any(not isinstance(key, str) or not key.strip() for key in ids) or len(set(ids)) != len(ids):
        raise ValueError("Use a nonempty list of views with unique identifiers")
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {"schema": "sharp2.metahuman_likeness/1", "status": "image_space_diagnostic",
              "metric_validated": False, "independent_view_validated": False,
              "rig_qualified": False, "F_ready": False, "views": []}
    with tempfile.TemporaryDirectory(prefix=".likeness-", dir=out.parent) as temp:
        staging = Path(temp) / "results"
        staging.mkdir()
        for i, view in enumerate(views, 1):
            result, stages = compare_view(view, manifest.parent)
            result["preview"] = f"view-{i:02d}.png"
            ok, png = cv2.imencode(".png", _preview(stages))
            if not ok:
                raise RuntimeError(f"Could not encode preview for view {result['id']}")
            (staging / result["preview"]).write_bytes(png.tobytes())
            report["views"].append(result)
        (staging / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        staging.rename(out)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evaluate(args.manifest, args.out)
    print(args.out / "report.json")

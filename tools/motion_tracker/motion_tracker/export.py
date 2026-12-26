"""JSON and CSV exports. Video paths are reduced to their file name."""
import csv
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .analysis import relative_motion

SCHEMA = "gs.motion_tracks.v1"


def _clean(values, digits=3):
    values = np.asarray(values, dtype=np.float64)
    if values.ndim == 1:
        return [round(float(v), digits) if np.isfinite(v) else None for v in values]
    return [_clean(row, digits) if np.isfinite(row).all() else None for row in values]


def payload(project, result, analysis=None, pose=None, external=None, clip=None):
    """With a clip, every frame number counts from its first frame."""
    tracks = {}
    for name, track in result["tracks"].items():
        item = dict(role=track["role"], position_px=_clean(track["position"]))
        if "segment" in track:
            item["body_segment"] = track["segment"]
        for key in ("error_px", "area_ratio", "courbure", "inclinaison_deg"):
            if key in track:
                item[key] = _clean(track[key])
        tracks[name] = item
    if project.mm_per_px > 0 and any(t["role"] == "reference" for t in result["tracks"].values()):
        height, relative = relative_motion(result, project.mm_per_px)
        for name, values in relative.items():
            tracks[name]["relative_mm"] = _clean(values)
        for name, values in relative_motion(result, project.mm_per_px, "lateral")[1].items():
            tracks[name]["relative_lateral_mm"] = _clean(values)
    else:
        height = None
    data = dict(schema=SCHEMA, status="diagnostic_only", metric_validated=False,
                video=Path(project.video).name, fps=result["fps"], size_px=result["size"], frames=result["count"],
                image_axes="x vers la droite, y vers le bas",
                relative_axis=("trois marques" if "marks_down" in result else
                               "tronc (pose)" if "trunk_down" in result else "vertical de l'image"),
                scale=dict(mm_per_px=project.mm_per_px or None, source=project.scale_source),
                segments=project.segments, tracks=tracks,
                camera_cumulative=[_clean(m[:2].ravel(), 5) for m in result["camera"]])
    if "camera_check" in result:
        data["camera_check"] = result["camera_check"]
    if "times" in result:
        data["times_s"] = _clean(result["times"], 4)
    if height is not None:
        data["reference_height_mm"] = _clean(height)
    if analysis is not None:
        data["analysis"] = analysis
    if pose is not None:
        data["pose"] = pose
    if clip is not None:
        data["clip"] = dict(asdict(clip), start_s=round(clip.first / result["fps"], 4), end_s=round(clip.last / result["fps"], 4))
    if external:
        data["external"] = external
    return data


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, data):
    """One row per frame and track."""
    with open(path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("frame", "time_s", "track", "role", "x_px", "y_px", "relative_mm", "relative_lateral_mm", "area_ratio",
                         "courbure", "inclinaison_deg"))
        times = data.get("times_s") or [round(k / data["fps"], 4) for k in range(data["frames"])]
        for name, track in data["tracks"].items():
            for k in range(data["frames"]):
                xy = track["position_px"][k] or ("", "")
                extra = [track[key][k] if key in track else None for key in
                         ("relative_mm", "relative_lateral_mm", "area_ratio", "courbure", "inclinaison_deg")]
                writer.writerow((k, times[k], name, track["role"], *xy,
                                 *("" if v is None else v for v in extra)))

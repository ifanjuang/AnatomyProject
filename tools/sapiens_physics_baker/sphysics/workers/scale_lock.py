from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

from sphysics.scale import ScaleObservation, resolve_scale

EVENT_PREFIX = "SPHYSICS_EVENT="

HEAD_LABELS = {2, 3, 4, 24, 25, 26, 27, 28}
FOOT_LABELS = {5, 9, 10, 14, 18, 19}


def emit(event: str, **payload) -> None:
    print(
        EVENT_PREFIX
        + json.dumps({"event": event, "time": time.time(), **payload}, separators=(",", ":")),
        flush=True,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--geometry-engine", required=True, choices=["sapiens", "ml_sharp"])
    p.add_argument("--output-dir", required=True)
    p.add_argument("--surface")
    p.add_argument("--surface-meta")
    p.add_argument("--pose-mhr70")
    p.add_argument("--mhr-final")
    p.add_argument("--mhr-final-meta")
    p.add_argument("--alignment")
    p.add_argument("--alignment-meta")
    p.add_argument("--depth-pro2-meta")
    p.add_argument("--ml-sharp-meta")
    p.add_argument("--observed-geometry-meta")
    p.add_argument("--user-height-m", type=float, default=None)
    p.add_argument("--warn-relative-disagreement", type=float, default=0.05)
    p.add_argument("--allow-anthropometric-fallback", action="store_true")
    p.add_argument("--require-resolved", action="store_true")
    return p.parse_args()


def load_json(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def pose_quality(path: str | None) -> dict[str, Any]:
    pose = load_json(path)
    if pose is None:
        return {
            "available": False,
            "upright_score": 0.0,
            "full_body_pose": False,
        }

    import numpy as np

    xy = np.asarray(pose["keypoints_xy"], dtype=np.float64)
    scores = np.asarray(pose["scores"], dtype=np.float64)
    if xy.shape[0] < 21 or scores.shape[0] < 21:
        return {
            "available": True,
            "upright_score": 0.0,
            "full_body_pose": False,
        }

    def midpoint(a: int, b: int):
        return 0.5 * (xy[a] + xy[b])

    def mean_score(*idx: int) -> float:
        return float(np.mean(scores[list(idx)]))

    shoulder = midpoint(5, 6)
    hip = midpoint(9, 10)
    ankle = midpoint(13, 14)

    torso = hip - shoulder
    leg_axis = ankle - hip
    denom = float(np.linalg.norm(torso) * np.linalg.norm(leg_axis))
    alignment = (
        float(np.dot(torso, leg_axis) / denom)
        if denom > 1e-8
        else 0.0
    )
    alignment = max(0.0, min(1.0, alignment))

    extension_scores = []
    for h, k, a in ((9, 11, 13), (10, 12, 14)):
        if min(scores[h], scores[k], scores[a]) < 0.20:
            continue
        direct = float(np.linalg.norm(xy[a] - xy[h]))
        chain = float(np.linalg.norm(xy[k] - xy[h]) + np.linalg.norm(xy[a] - xy[k]))
        if chain > 1e-8:
            extension_scores.append(max(0.0, min(1.0, direct / chain)))
    leg_extension = float(np.mean(extension_scores)) if extension_scores else 0.0

    head_score = mean_score(0, 1, 2)
    ankle_score = max(
        min(float(scores[13]), float(scores[17])),
        min(float(scores[14]), float(scores[20])),
    )
    confidence = min(1.0, min(head_score, ankle_score) / 0.65)
    upright = alignment * leg_extension * confidence

    return {
        "available": True,
        "upright_score": upright,
        "torso_leg_alignment": alignment,
        "leg_extension": leg_extension,
        "head_score": head_score,
        "ankle_heel_score": ankle_score,
        "full_body_pose": bool(upright >= 0.72),
    }


def observed_stature(
    surface_path: str | None,
    surface_meta_path: str | None,
    pose_info: dict[str, Any],
) -> dict[str, Any] | None:
    if not surface_path or not surface_meta_path:
        return None
    sp = Path(surface_path)
    mp = Path(surface_meta_path)
    if not sp.is_file() or not mp.is_file():
        return None

    import numpy as np

    surface = np.load(sp)
    required = {"vertices", "semantic_label", "source_grid_xy"}
    if not required.issubset(surface.files):
        return None

    vertices = np.asarray(surface["vertices"], dtype=np.float64)
    labels = np.asarray(surface["semantic_label"], dtype=np.int32)
    xy = np.asarray(surface["source_grid_xy"], dtype=np.int32)
    meta = json.loads(mp.read_text(encoding="utf-8"))
    h, w = [int(x) for x in meta["raster_size_hw"]]

    head = np.isin(labels, list(HEAD_LABELS))
    foot = np.isin(labels, list(FOOT_LABELS))
    if int(head.sum()) < 8 or int(foot.sum()) < 8:
        return {
            "usable": False,
            "reason": "head_or_foot_not_observed",
            "head_vertices": int(head.sum()),
            "foot_vertices": int(foot.sum()),
        }

    head_y = xy[head, 1]
    foot_y = xy[foot, 1]
    top_cut = float(np.quantile(head_y, 0.12))
    bottom_cut = float(np.quantile(foot_y, 0.88))
    head_tip = head & (xy[:, 1] <= top_cut)
    foot_tip = foot & (xy[:, 1] >= bottom_cut)

    if int(head_tip.sum()) < 3 or int(foot_tip.sum()) < 3:
        return {"usable": False, "reason": "insufficient_extreme_samples"}

    head_pos = np.median(vertices[head_tip], axis=0)
    foot_pos = np.median(vertices[foot_tip], axis=0)
    measured = float(np.linalg.norm(head_pos - foot_pos))

    image_edge_margin = max(2, int(round(0.005 * h)))
    touches_top = int(head_y.min()) <= image_edge_margin
    touches_bottom = int(foot_y.max()) >= h - 1 - image_edge_margin
    upright_score = float(pose_info.get("upright_score", 0.0))
    usable = (
        math.isfinite(measured)
        and measured > 0.25
        and not touches_top
        and not touches_bottom
        and upright_score >= 0.72
    )

    confidence = min(
        0.88,
        max(0.0, upright_score) * (0.95 if not touches_top and not touches_bottom else 0.4),
    )

    return {
        "usable": bool(usable),
        "reason": "ok" if usable else "partial_or_non_upright_body",
        "measured_height_units": measured,
        "confidence": confidence,
        "touches_top": touches_top,
        "touches_bottom": touches_bottom,
        "upright_score": upright_score,
        "head_vertices": int(head.sum()),
        "foot_vertices": int(foot.sum()),
        "raster_size_hw": [h, w],
    }


def mhr_assisted_stature(
    mhr_final_path: str | None,
    alignment_path: str | None,
) -> dict[str, Any] | None:
    if not mhr_final_path or not alignment_path:
        return None

    import numpy as np

    fp = Path(mhr_final_path)
    ap = Path(alignment_path)
    if not fp.is_file() or not ap.is_file():
        return None

    final = np.load(fp)
    alignment = np.load(ap)
    if "neutral_stature_m" not in final or "scale" not in alignment:
        return None

    neutral_m = float(np.asarray(final["neutral_stature_m"]).reshape(-1)[0])
    align_scale = float(np.asarray(alignment["scale"]).reshape(-1)[0])
    measured_units = neutral_m * align_scale

    if not all(map(math.isfinite, (neutral_m, align_scale, measured_units))):
        return None
    if neutral_m <= 0.0 or align_scale <= 0.0 or measured_units <= 0.0:
        return None

    return {
        "usable": True,
        "neutral_mhr_stature_m": neutral_m,
        "mhr_to_observed_similarity_scale": align_scale,
        "measured_height_units": measured_units,
        "confidence": 0.94,
        "method": "neutral_mhr_stature_times_mhr_to_observed_similarity_scale",
    }


def main() -> int:
    args = parse_args()
    out = Path(args.output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    observations: list[ScaleObservation] = []
    evidence: dict[str, Any] = {}

    dp2_meta = load_json(args.depth_pro2_meta)
    sharp_meta = load_json(args.ml_sharp_meta)
    observed_meta = load_json(args.observed_geometry_meta)

    if dp2_meta and bool(dp2_meta.get("metric", False)):
        observations.append(
            ScaleObservation(
                source="depthpro2",
                meters_per_unit=1.0,
                confidence=0.96,
                kind="metric_depth",
                authoritative=True,
                note="Depth Pro 2 depth is camera-Z in meters.",
            )
        )
        evidence["depthpro2"] = {
            "metric": True,
            "focallength_px": dp2_meta.get("focallength_px"),
            "focal_source": dp2_meta.get("focal_source"),
        }

    if sharp_meta and bool(sharp_meta.get("metric", False)):
        observations.append(
            ScaleObservation(
                source="ml-sharp",
                meters_per_unit=1.0,
                confidence=0.92,
                kind="metric_gaussian_scene",
                authoritative=True,
                note="Official SHARP output is metric with absolute scale.",
            )
        )
        evidence["ml_sharp"] = {
            "metric": True,
            "absolute_scale": sharp_meta.get("absolute_scale"),
        }

    if observed_meta:
        metric_source = str(observed_meta.get("metric_source") or "")
        if metric_source == "sapiens2_pointmap":
            observations.append(
                ScaleObservation(
                    source="sapiens_pointmap",
                    meters_per_unit=1.0,
                    confidence=0.76,
                    kind="learned_metric_pointmap",
                    authoritative=False,
                    note="Sapiens Pointmap is converted to metric by the predicted scale.",
                )
            )
        evidence["observed_geometry"] = {
            "metric_source": metric_source,
            "role": observed_meta.get("role"),
        }

    pose_info = pose_quality(args.pose_mhr70)
    evidence["pose"] = pose_info
    observed_height = observed_stature(args.surface, args.surface_meta, pose_info)
    if observed_height is not None:
        evidence["observed_height"] = observed_height

    mhr_height = mhr_assisted_stature(args.mhr_final, args.alignment)
    if mhr_height is not None:
        evidence["mhr_height"] = mhr_height
        # The fitted MHR is a useful anthropometric cross-check even without
        # a user-entered height. Since alignment maps MHR meters into observed
        # geometry units, its reciprocal is meters per observed unit.
        align_scale = float(mhr_height["mhr_to_observed_similarity_scale"])
        observations.append(
            ScaleObservation(
                source="sam3d_body_mhr",
                meters_per_unit=1.0 / align_scale,
                confidence=0.62,
                kind="anthropometric_structural_prior",
                authoritative=False,
                note="MHR metric body aligned to observed geometry.",
            )
        )

    user_measurement: dict[str, Any] | None = None
    if args.user_height_m is not None:
        target = float(args.user_height_m)
        if not math.isfinite(target) or not (0.5 <= target <= 2.8):
            raise ValueError(f"Implausible user height: {target} m")

        if mhr_height is not None:
            measured = float(mhr_height["measured_height_units"])
            confidence = float(mhr_height["confidence"])
            method = "mhr_assisted"
        elif observed_height and bool(observed_height.get("usable", False)):
            measured = float(observed_height["measured_height_units"])
            confidence = float(observed_height["confidence"])
            method = "observed_full_body"
        else:
            measured = 0.0
            confidence = 0.0
            method = "requires_structural_fit"

        if measured > 0.0:
            observations.append(
                ScaleObservation.from_height(
                    source="user_height",
                    measured_height_units=measured,
                    target_height_m=target,
                    confidence=confidence,
                    kind="user_calibration",
                    authoritative=True,
                    note=f"User height calibrated via {method}.",
                )
            )
            user_measurement = {
                "target_height_m": target,
                "measured_height_before_scale": measured,
                "method": method,
                "confidence": confidence,
            }
        else:
            user_measurement = {
                "target_height_m": target,
                "method": method,
                "confidence": 0.0,
            }

    unresolved_user_height = (
        args.user_height_m is not None
        and not any(o.source == "user_height" for o in observations)
    )

    if unresolved_user_height:
        # Keep provider metric information for preview/debug, but do not claim
        # the user's requested stature has been applied.
        base = [o for o in observations if o.source != "sam3d_body_mhr"]
        if base:
            base_resolution = resolve_scale(
                base,
                warn_relative_disagreement=float(args.warn_relative_disagreement),
            )
            global_scale = float(base_resolution.meters_per_unit)
            confidence = min(0.49, float(base_resolution.confidence))
            primary_source = base_resolution.primary_source
            used_sources = list(base_resolution.used_sources)
        else:
            global_scale = 1.0
            confidence = 0.0
            primary_source = "none"
            used_sources = []

        result = {
            "schema": "humanasset.scale_lock.v1",
            "locked": False,
            "status": "requires_structural_fit",
            "global_scale_factor": global_scale,
            "meters_per_input_unit": global_scale,
            "confidence": confidence,
            "primary_source": primary_source,
            "used_sources": used_sources,
            "relative_spread": None,
            "warnings": [
                "user_height_not_applied",
                "partial_or_non_upright_body_requires_mhr_assisted_scale",
            ],
            "user_measurement": user_measurement,
            "evidence": evidence,
        }
        if args.require_resolved:
            raise RuntimeError(
                "Scale could not be locked to the user height. "
                "Enable Structural Body (SAM 3D Body -> MHR) for partial/non-upright input."
            )
    else:
        if not observations:
            observations.append(
                ScaleObservation(
                    source="unknown",
                    meters_per_unit=1.0,
                    confidence=0.25,
                    kind="uncalibrated",
                    authoritative=False,
                    note="No metric provider was available; keeping provider units.",
                )
            )

        resolution = resolve_scale(
            observations,
            warn_relative_disagreement=float(args.warn_relative_disagreement),
        )
        result = {
            "schema": "humanasset.scale_lock.v1",
            "locked": True,
            "status": resolution.status,
            "global_scale_factor": float(resolution.meters_per_unit),
            "meters_per_input_unit": float(resolution.meters_per_unit),
            "confidence": float(resolution.confidence),
            "primary_source": resolution.primary_source,
            "used_sources": list(resolution.used_sources),
            "relative_spread": float(resolution.relative_spread),
            "warnings": list(resolution.warnings),
            "user_measurement": user_measurement,
            "evidence": evidence,
        }

    hash_payload = {k: v for k, v in result.items() if k != "scale_hash"}
    result["scale_hash"] = canonical_hash(hash_payload)
    result["created_unix"] = time.time()

    (out / "scale_lock.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    emit(
        "scale_lock_complete",
        locked=result["locked"],
        status=result["status"],
        factor=result["global_scale_factor"],
        confidence=result["confidence"],
        source=result["primary_source"],
        scale_hash=result["scale_hash"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build a conservative multiview constraint graph for few-view reconstruction.

VGGT-Omega supplies the common camera frame.  RoMa-Omega pair reports supply
independent dense evidence.  This module decides whether a pycolmap bundle
adjustment is sufficiently constrained to be useful; it never runs SfM from
scratch and never replaces VGGT as the initial global geometry.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median
from typing import Any


def _p(x: str | Path) -> str:
    return str(Path(x).resolve())


def _finite(x: Any, default: float = 0.0) -> float:
    try:
        v = float(x)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def _load_report(edge: dict[str, Any]) -> dict[str, Any]:
    report = edge.get("report_data")
    if report is not None:
        if not isinstance(report, dict):
            raise ValueError("report_data must be an object")
        return dict(report)
    path = edge.get("report") or edge.get("roma_report")
    if path is None:
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _load_optional_json(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return dict(value)
    path = Path(value)
    if not path.is_file():
        raise FileNotFoundError(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object in {path}")
    return data


def splatreg_quality(report: dict[str, Any] | None) -> float | None:
    """Bounded corroboration score. None means SplatReg was not run."""
    if report is None:
        return None
    if not bool(report.get("accepted", False)):
        return 0.0
    guard = report.get("guard") or {}
    gain = _finite(guard.get("heldout_median_relative_gain"), 0.0)
    gain_score = max(0.0, min(1.0, 0.5 + 2.5 * gain))
    drot = max(0.0, _finite(guard.get("delta_rotation_deg"), 99.0))
    dtrans = max(0.0, _finite(guard.get("delta_translation_fraction_of_target_extent"), 99.0))
    correction_score = math.exp(-drot / 4.0) * math.exp(-dtrans / 0.05)
    cov = guard.get("covariance") or {}
    cov_score = 1.0 if bool(cov.get("available", False)) and cov.get("reason") is None else 0.0
    return float(0.45 * gain_score + 0.35 * correction_score + 0.20 * cov_score)


def edge_quality(report: dict[str, Any], splatreg_report: dict[str, Any] | None = None) -> float:
    """Return a bounded evidence score, not a geometric probability."""
    if not bool(report.get("accepted", False)):
        return 0.0
    ratio = max(0.0, min(1.0, _finite(report.get("inlier_ratio"))))
    coverage = max(0.0, min(1.0, _finite(report.get("candidate_coverage")) / 0.25))
    err = report.get("median_sampson_px")
    err_score = math.exp(-max(0.0, _finite(err, 9.0)) / 2.0) if err is not None else 0.5
    inliers = max(0.0, _finite(report.get("inliers")))
    count_score = max(0.0, min(1.0, math.log1p(inliers) / math.log1p(1000.0)))
    roma = float(0.45 * ratio + 0.25 * coverage + 0.20 * err_score + 0.10 * count_score)
    sq = splatreg_quality(splatreg_report)
    if sq is None:
        return roma
    # SplatReg is corroboration only; RoMa remains the primary pair evidence.
    return float(0.80 * roma + 0.20 * sq)


def _endpoint(value: Any, images: list[str], by_path: dict[str, int]) -> int:
    if isinstance(value, int):
        if not 0 <= value < len(images):
            raise IndexError(value)
        return value
    key = _p(value)
    if key not in by_path:
        raise ValueError(f"edge endpoint is not in image list: {value}")
    return by_path[key]


def _components(n: int, edges: list[dict[str, Any]]) -> list[list[int]]:
    adj = [set() for _ in range(n)]
    for e in edges:
        a, b = int(e["a_index"]), int(e["b_index"])
        adj[a].add(b)
        adj[b].add(a)
    seen: set[int] = set()
    out: list[list[int]] = []
    for root in range(n):
        if root in seen:
            continue
        stack = [root]
        comp: list[int] = []
        seen.add(root)
        while stack:
            u = stack.pop()
            comp.append(u)
            for v in sorted(adj[u]):
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        out.append(sorted(comp))
    return out


def recommend_ba(graph: dict[str, Any], *, min_views: int = 4,
                 min_median_quality: float = 0.50,
                 min_total_inliers: int = 200) -> dict[str, Any]:
    n = int(graph["view_count"])
    if n < min_views:
        return {"enabled": False, "reason": "too_few_views", "mode": "vggt_only"}
    if not graph["connected"]:
        return {"enabled": False, "reason": "constraint_graph_disconnected", "mode": "vggt_only"}
    if int(graph["cycle_rank"]) < 1:
        return {"enabled": False, "reason": "no_constraint_cycle", "mode": "vggt_only"}
    if float(graph["median_edge_quality"]) < min_median_quality:
        return {"enabled": False, "reason": "weak_dense_evidence", "mode": "vggt_only"}
    if int(graph["total_inliers"]) < min_total_inliers:
        return {"enabled": False, "reason": "insufficient_dense_inliers", "mode": "vggt_only"}
    return {
        "enabled": True,
        "reason": "well_constrained_dense_graph",
        "mode": "pycolmap_refine_only",
        "refine_focal_length": False,
        "refine_principal_point": False,
        "min_track_length": 2,
    }


def build_graph(images: list[str | Path], edges: list[dict[str, Any]]) -> dict[str, Any]:
    if len(images) < 2:
        raise ValueError("at least two views are required")
    paths = [_p(x) for x in images]
    if len(set(paths)) != len(paths):
        raise ValueError("duplicate images are not allowed")
    by_path = {p: i for i, p in enumerate(paths)}

    best: dict[tuple[int, int], dict[str, Any]] = {}
    rejected: list[dict[str, Any]] = []
    for source in edges:
        row = dict(source)
        a_raw = row.get("a", row.get("anchor", row.get("image_a")))
        b_raw = row.get("b", row.get("candidate", row.get("image_b")))
        if a_raw is None or b_raw is None:
            raise ValueError("each edge needs a/b endpoints")
        a = _endpoint(a_raw, paths, by_path)
        b = _endpoint(b_raw, paths, by_path)
        if a == b:
            rejected.append({"a_index": a, "b_index": b, "reason": "self_edge"})
            continue
        report = _load_report(row)
        splatreg_report = _load_optional_json(row.get("splatreg_report_data", row.get("splatreg_report")))
        roma_accepted = bool(report.get("accepted", False))
        splatreg_ran = splatreg_report is not None
        splatreg_accepted = bool(splatreg_report.get("accepted", False)) if splatreg_ran else None
        accepted = roma_accepted and (not splatreg_ran or bool(splatreg_accepted))
        quality = edge_quality(report, splatreg_report)
        normalized = {
            "a_index": a,
            "b_index": b,
            "a": paths[a],
            "b": paths[b],
            "accepted": accepted,
            "roma_accepted": roma_accepted,
            "splatreg_status": "accepted" if splatreg_accepted is True else ("rejected" if splatreg_ran else "not_run"),
            "splatreg_quality": splatreg_quality(splatreg_report),
            "splatreg_report": row.get("splatreg_report"),
            "quality": quality,
            "inliers": int(max(0, _finite(report.get("inliers")))),
            "inlier_ratio": _finite(report.get("inlier_ratio")),
            "candidate_coverage": _finite(report.get("candidate_coverage")),
            "median_sampson_px": report.get("median_sampson_px"),
            "dense": row.get("dense") or row.get("roma_dense"),
            "report": row.get("report") or row.get("roma_report"),
        }
        if not accepted:
            if not roma_accepted:
                normalized["reason"] = report.get("reason", "dense_validation_rejected")
            else:
                guard = (splatreg_report or {}).get("guard") or {}
                reasons = guard.get("reasons") or []
                normalized["reason"] = "splatreg_guard_rejected"
                normalized["splatreg_reasons"] = list(reasons)
            rejected.append(normalized)
            continue
        key = tuple(sorted((a, b)))
        prev = best.get(key)
        if prev is None or (quality, normalized["inliers"]) > (prev["quality"], prev["inliers"]):
            if prev is not None:
                duplicate = dict(prev)
                duplicate["reason"] = "duplicate_weaker_edge"
                rejected.append(duplicate)
            best[key] = normalized
        else:
            normalized["reason"] = "duplicate_weaker_edge"
            rejected.append(normalized)

    accepted_edges = sorted(best.values(), key=lambda e: (e["a_index"], e["b_index"]))
    comps = _components(len(paths), accepted_edges)
    degrees = [0] * len(paths)
    support = [0.0] * len(paths)
    for e in accepted_edges:
        a, b = e["a_index"], e["b_index"]
        degrees[a] += 1
        degrees[b] += 1
        support[a] += e["quality"]
        support[b] += e["quality"]
    q = [float(e["quality"]) for e in accepted_edges]
    total_inliers = sum(int(e["inliers"]) for e in accepted_edges)
    cycle_rank = len(accepted_edges) - len(paths) + len(comps)
    graph = {
        "version": 1,
        "view_count": len(paths),
        "images": paths,
        "accepted_edges": accepted_edges,
        "rejected_edges": rejected,
        "accepted_edge_count": len(accepted_edges),
        "components": comps,
        "connected": len(comps) == 1,
        "cycle_rank": max(0, int(cycle_rank)),
        "degrees": degrees,
        "view_support": support,
        "median_edge_quality": float(median(q)) if q else 0.0,
        "total_inliers": int(total_inliers),
        "geometry_source": "vggt-omega",
        "constraint_source": "roma-omega + optional splatreg guarded corroboration",
    }
    graph["ba_recommendation"] = recommend_ba(graph)
    return graph


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", help="JSON with images[] and edges[]")
    p.add_argument("output")
    a = p.parse_args(argv)
    data = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    out = build_graph(data["images"], data.get("edges", []))
    Path(a.output).write_text(json.dumps(out, indent=2, allow_nan=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

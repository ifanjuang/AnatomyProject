"""Run optional guarded SplatReg checks on accepted Sharp2 few-view edges.

Input edge manifests remain RoMa-first.  A separate splat manifest provides one
local metric GS per view.  Each edge may point to its accepted pose_scale JSON.
Edges missing either local GS or metric pose are explicitly skipped, not failed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from splatreg_refine import refine_edge


def _resolve(base: Path, value: str | None) -> str | None:
    if not value:
        return None
    p = Path(value)
    if not p.is_absolute():
        p = (base / p).resolve()
    return str(p)


def _view_map(splats_json: str | Path) -> dict[int, str]:
    path = Path(splats_json).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else data.get("views", [])
    out: dict[int, str] = {}
    for row in rows:
        idx = int(row["index"])
        ply = _resolve(path.parent, row.get("ply"))
        if ply is None:
            continue
        if idx in out:
            raise ValueError(f"duplicate splat view index {idx}")
        out[idx] = ply
    return out


def augment_edges(edges_json: str | Path, splats_json: str | Path, output_dir: str | Path,
                  *, transform: str = "se3", quality: str = "balanced", max_iters: int = 12,
                  samples: int = 4096, device: str | None = None) -> dict[str, Any]:
    src_path = Path(edges_json).resolve()
    data = json.loads(src_path.read_text(encoding="utf-8"))
    views = _view_map(splats_json)
    out = Path(output_dir).resolve(); out.mkdir(parents=True, exist_ok=True)
    result_edges = []
    stats = {"attempted": 0, "accepted": 0, "rejected": 0, "skipped": 0}

    for n, edge0 in enumerate(data.get("edges", [])):
        edge = dict(edge0)
        # Never reuse stale decisions when re-running an augmented manifest.
        for key in ("splatreg_report", "splatreg_report_data", "splatreg_accepted", "splatreg_skip_reason"):
            edge.pop(key, None)
        for key in ("report", "dense", "roma_report", "roma_dense", "pose_scale_report", "metric_pose_report"):
            if isinstance(edge.get(key), str):
                edge[key] = _resolve(src_path.parent, edge[key])
        a = int(edge.get("a", edge.get("a_index")))
        b = int(edge.get("b", edge.get("b_index")))
        roma_accepted = edge.get("accepted")
        if roma_accepted is None:
            from multiview_graph import _load_report
            roma_accepted = _load_report(edge).get("accepted", False)
        if not bool(roma_accepted):
            edge["splatreg_skip_reason"] = "roma_edge_not_accepted"
            stats["skipped"] += 1; result_edges.append(edge); continue
        target = views.get(a); source = views.get(b)
        if not target or not source or not Path(target).is_file() or not Path(source).is_file():
            edge["splatreg_skip_reason"] = "missing_local_splat"
            stats["skipped"] += 1; result_edges.append(edge); continue
        pose = edge.get("pose_scale_report") or edge.get("metric_pose_report")
        pose = _resolve(src_path.parent, pose)
        if not pose or not Path(pose).is_file():
            edge["splatreg_skip_reason"] = "missing_metric_pose_report"
            stats["skipped"] += 1; result_edges.append(edge); continue

        report_path = out / f"pair_{n:02d}_{a}_{b}_splatreg.json"
        stats["attempted"] += 1
        try:
            rep = refine_edge(target, source, pose, report_path, transform=transform,
                              quality=quality, max_iters=max_iters, samples=samples, device=device)
            edge["splatreg_report"] = str(report_path)
            edge["splatreg_accepted"] = bool(rep.get("accepted", False))
            if rep.get("accepted"):
                stats["accepted"] += 1
            else:
                stats["rejected"] += 1
        except Exception as exc:
            # Optional corroboration must not destroy the RoMa manifest. A runtime
            # failure is recorded as unavailable, not converted into a false rejection.
            edge["splatreg_skip_reason"] = f"runtime_unavailable:{type(exc).__name__}:{exc}"
            stats["skipped"] += 1
        result_edges.append(edge)

    manifest = dict(data)
    manifest["version"] = max(int(data.get("version", 1)), 2)
    manifest["edges"] = result_edges
    manifest["splatreg"] = {
        "mode": "guarded_optional_corroboration",
        "transform": transform,
        "quality": quality,
        "max_iters": int(max_iters),
        "samples": int(samples),
        "splats_manifest": str(Path(splats_json).resolve()),
        "stats": stats,
    }
    dest = out / "multiview_edges_splatreg.json"
    dest.write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edges_json")
    p.add_argument("splats_json")
    p.add_argument("output_dir")
    p.add_argument("--transform", choices=("se3", "sim3"), default="se3")
    p.add_argument("--quality", default="balanced")
    p.add_argument("--max-iters", type=int, default=12)
    p.add_argument("--samples", type=int, default=4096)
    p.add_argument("--device")
    a = p.parse_args(argv)
    r = augment_edges(a.edges_json, a.splats_json, a.output_dir, transform=a.transform,
                      quality=a.quality, max_iters=a.max_iters, samples=a.samples, device=a.device)
    print(json.dumps(r["splatreg"]["stats"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

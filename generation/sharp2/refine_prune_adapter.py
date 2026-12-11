"""Safe Sharp2 wrapper around the pinned upstream REFINE post-process pruner.

REFINE is intentionally final-stage only.  Sharp2 does not reimplement its score.
The upstream script prunes the vertex element; this adapter restores every
non-vertex PLY element from the original Sharp2/LichtFeld file and validates
that the Gaussian vertex schema was preserved before publishing a candidate.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def _plydata():
    try:
        from plyfile import PlyData, PlyElement
        return PlyData, PlyElement
    except ImportError as exc:
        raise RuntimeError("plyfile is required for safe REFINE wrapping") from exc


def restore_nonvertex_elements(original_ply: str | Path, pruned_ply: str | Path,
                               output_ply: str | Path) -> dict[str, Any]:
    PlyData, PlyElement = _plydata()
    original = PlyData.read(str(original_ply))
    pruned = PlyData.read(str(pruned_ply))
    if not original.elements or not pruned.elements:
        raise ValueError("invalid PLY: no elements")
    ov = original.elements[0]; pv = pruned.elements[0]
    if ov.name != "vertex" or pv.name != "vertex":
        raise ValueError("expected vertex as first PLY element")
    oprops = [p.name for p in ov.properties]; pprops = [p.name for p in pv.properties]
    if oprops != pprops:
        raise ValueError("REFINE changed the Gaussian vertex schema")
    if len(pv.data) > len(ov.data):
        raise ValueError("pruned PLY has more vertices than source")
    # Keep pruned vertex exactly as produced upstream, preserve all original
    # sidecar elements (Sharp/metadata/camera extensions) byte-semantically via plyfile data.
    elements = [PlyElement.describe(pv.data, "vertex")]
    for elem in original.elements[1:]:
        elements.append(PlyElement.describe(elem.data, elem.name))
    dest = Path(output_ply); dest.parent.mkdir(parents=True, exist_ok=True)
    PlyData(elements, text=bool(original.text), byte_order=original.byte_order).write(str(dest))
    return {
        "source_vertices": int(len(ov.data)),
        "output_vertices": int(len(pv.data)),
        "removed_vertices": int(len(ov.data) - len(pv.data)),
        "preserved_nonvertex_elements": [e.name for e in original.elements[1:]],
        "vertex_properties": oprops,
    }


def run_refine(original_ply: str | Path, cameras_json: str | Path, output_dir: str | Path,
               *, prune_ratio: float = 0.20, refine_script: str | Path | None = None,
               python_exe: str | Path | None = None) -> dict[str, Any]:
    ratio = float(prune_ratio)
    if not 0.0 <= ratio < 1.0:
        raise ValueError("prune_ratio must be in [0,1)")
    root = Path(__file__).resolve().parent
    script = Path(refine_script) if refine_script else root / "sources" / "REFINE" / "REFINE_pruning.py"
    if not script.is_file():
        raise FileNotFoundError(f"Pinned REFINE script not found: {script}; rerun setup.ps1")
    out = Path(output_dir).resolve(); out.mkdir(parents=True, exist_ok=True)
    raw_dir = out / "upstream"; raw_dir.mkdir(exist_ok=True)
    exe = str(python_exe or sys.executable)
    cmd = [exe, str(script), "--start_pointcloud", str(Path(original_ply).resolve()),
           "--json_path", str(Path(cameras_json).resolve()), "--output_path", str(raw_dir),
           "--prune_percent", str(ratio)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    (out / "refine.log").write_text(proc.stdout, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"REFINE failed with exit {proc.returncode}; see {out/'refine.log'}")
    raw = raw_dir / "point_cloud.ply"
    if not raw.is_file() or raw.stat().st_size == 0:
        raise RuntimeError("REFINE did not produce point_cloud.ply")
    final = out / "point_cloud.ply"
    audit = restore_nonvertex_elements(original_ply, raw, final)
    expected_removed = int(audit["source_vertices"] * ratio)
    if abs(audit["removed_vertices"] - expected_removed) > 1:
        raise RuntimeError("REFINE output count does not match requested pruning ratio")
    report = {
        "version": 1,
        "tool": "REFINE",
        "mode": "final_postprocess_only",
        "prune_ratio": ratio,
        "output_ply": str(final),
        "upstream_script": str(script.resolve()),
        "audit": audit,
        "quality_gate_required": True,
        "note": "Candidate only. Sharp2 must render/compare against source cameras before replacing the active GS.",
    }
    (out / "refine_report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return report


def main(argv=None) -> int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original_ply"); p.add_argument("cameras_json"); p.add_argument("output_dir")
    p.add_argument("--prune", type=float, default=.20); p.add_argument("--refine-script"); p.add_argument("--python")
    a=p.parse_args(argv)
    r=run_refine(a.original_ply,a.cameras_json,a.output_dir,prune_ratio=a.prune,
                 refine_script=a.refine_script,python_exe=a.python)
    print(json.dumps(r,indent=2)); return 0

if __name__=='__main__': raise SystemExit(main())

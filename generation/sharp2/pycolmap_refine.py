"""Optional pycolmap bundle-adjustment refinement for a Sharp2 VGGT/RoMa dataset.

This never runs feature extraction, matching, or incremental reconstruction.  It
only refines the initialized COLMAP reconstruction written by colmap_multiview.py.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import tempfile
from pathlib import Path


def refine(sparse_path: str | Path, output_path: str | Path, *,
           refine_focal_length: bool = False,
           refine_principal_point: bool = False,
           min_track_length: int = 2,
           max_iterations: int = 100) -> dict:
    src = Path(sparse_path).resolve(); dst = Path(output_path).resolve()
    if src == dst or src in dst.parents or dst in src.parents:
        raise ValueError("BA output must be disjoint from the source reconstruction")
    if dst.exists():
        raise FileExistsError("BA output already exists; choose a fresh candidate directory")
    if not src.is_dir():
        raise FileNotFoundError(src)
    if min_track_length < 2 or max_iterations < 1:
        raise ValueError("Invalid BA limits")
    try:
        import pycolmap
    except ImportError as e:
        raise RuntimeError("pycolmap is not installed; keep VGGT poses or install a compatible COLMAP/pycolmap build") from e
    rec = pycolmap.Reconstruction(str(src))
    before = float(rec.compute_mean_reprojection_error()) if rec.num_points3D() else None
    if before is None or not math.isfinite(before) or before < 0:
        raise ValueError("BA requires a finite nonnegative baseline reprojection error")
    if rec.num_reg_images() < 4:
        raise ValueError("BA is disabled for fewer than 4 registered views")
    if rec.num_points3D() < 32:
        raise ValueError("not enough RoMa-derived tracks for BA")
    options = pycolmap.BundleAdjustmentOptions()
    options.refine_focal_length = bool(refine_focal_length)
    options.refine_principal_point = bool(refine_principal_point)
    options.refine_extra_params = False
    options.refine_points3D = True
    if hasattr(options, "min_track_length"):
        options.min_track_length = int(min_track_length)
    options.print_summary = False
    ceres = getattr(options, "ceres", None)
    if ceres is not None and hasattr(ceres, "solver_options") and hasattr(ceres.solver_options, "max_num_iterations"):
        ceres.solver_options.max_num_iterations = int(max_iterations)
    result = pycolmap.bundle_adjustment(rec, options)
    after = float(rec.compute_mean_reprojection_error()) if rec.num_points3D() else None
    accepted = bool(
        after is not None and math.isfinite(after) and after >= 0 and
        after <= before * 1.01 + 1e-6
    )
    reason = "ok" if accepted else "reprojection_regressed_or_nonfinite"
    if accepted:
        # No destructive replacement. Stage the complete reconstruction in a
        # sibling directory, then rename it only if writing succeeded.
        dst.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=dst.name+'.stage-', dir=dst.parent))
        try:
            rec.write(str(stage))
            if not any(stage.iterdir()):
                raise RuntimeError("BA did not write a reconstruction")
            if dst.exists():
                raise FileExistsError("BA destination appeared during processing")
            stage.rename(dst)
        finally:
            if stage.exists(): shutil.rmtree(stage)

    return {
        "accepted": accepted,
        "reason": reason,
        "backend": "pycolmap.bundle_adjustment",
        "registered_images": int(rec.num_reg_images()),
        "points3D": int(rec.num_points3D()),
        "mean_reprojection_before_px": before,
        "mean_reprojection_after_px": after,
        "refine_focal_length": bool(refine_focal_length),
        "refine_principal_point": bool(refine_principal_point),
        "min_track_length": int(min_track_length),
        "result_summary": str(result),
        "output": str(dst),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sparse_path"); p.add_argument("output_path")
    p.add_argument("--refine-focal", action="store_true", help="Opt in to focal refinement; disabled by default for few-view VGGT initialization")
    p.add_argument("--refine-principal-point", action="store_true")
    p.add_argument("--min-track-length", type=int, default=2)
    p.add_argument("--max-iterations", type=int, default=100)
    p.add_argument("--report")
    a = p.parse_args(argv)
    r = refine(a.sparse_path, a.output_path, refine_focal_length=a.refine_focal,
               refine_principal_point=a.refine_principal_point, min_track_length=a.min_track_length,
               max_iterations=a.max_iterations)
    text = json.dumps(r, indent=2, allow_nan=False)
    if a.report:
        Path(a.report).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

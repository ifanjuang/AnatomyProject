"""Guarded SplatReg refinement for Sharp2 few-view edges.

SplatReg never replaces VGGT/RoMa/DP2 initialization here.  It receives the
metric candidate->anchor transform already solved by Sharp2 and may only make a
small SE(3) correction.  The refined pose is accepted only when independent
held-out geometry, convergence, ambiguity and covariance gates all pass.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np


def _finite_float(value: Any) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _rotation_deg(R: np.ndarray) -> float:
    x = (float(np.trace(R)) - 1.0) * 0.5
    return math.degrees(math.acos(float(np.clip(x, -1.0, 1.0))))


def _rigid_from_pose_scale(report: dict[str, Any]) -> np.ndarray:
    """Return candidate->anchor metric SE(3) from a successful pose_scale report."""
    if not bool(report.get("accepted", False)):
        raise ValueError("pose_scale report is not accepted")
    R = np.asarray(report.get("anchor_from_candidate_R"), dtype=np.float64)
    t = np.asarray(report.get("anchor_from_candidate_t_m"), dtype=np.float64)
    if R.shape != (3, 3) or t.shape != (3,) or not np.isfinite(R).all() or not np.isfinite(t).all():
        raise ValueError("pose_scale report lacks a finite candidate->anchor transform")
    if not np.allclose(R.T @ R, np.eye(3), atol=2e-4) or not np.isclose(np.linalg.det(R), 1.0, atol=2e-4):
        raise ValueError("pose_scale candidate->anchor rotation is invalid")
    T = np.eye(4, dtype=np.float64)
    T[:3, :3] = R
    T[:3, 3] = t
    return T


def _decompose_sim3(T: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    A = np.asarray(T[:3, :3], dtype=np.float64)
    det = float(np.linalg.det(A))
    if not math.isfinite(det) or det <= 0:
        raise ValueError("refined transform has invalid linear block")
    s = det ** (1.0 / 3.0)
    R = A / s
    if not np.allclose(R.T @ R, np.eye(3), atol=3e-3) or not np.isclose(np.linalg.det(R), 1.0, atol=3e-3):
        raise ValueError("refined transform is not a proper similarity")
    return R, np.asarray(T[:3, 3], dtype=np.float64), float(s)


def _transform_points(points: np.ndarray, T: np.ndarray) -> np.ndarray:
    return np.asarray(points, dtype=np.float64) @ T[:3, :3].T + T[:3, 3]


def _deterministic_sample(points: np.ndarray, n: int, seed: int) -> np.ndarray:
    p = np.asarray(points, dtype=np.float64)
    good = np.isfinite(p).all(axis=1)
    p = p[good]
    if len(p) <= n:
        return p
    rng = np.random.default_rng(seed)
    ids = np.sort(rng.choice(len(p), size=n, replace=False))
    return p[ids]


def _nn_distances(source: np.ndarray, target: np.ndarray, chunk: int = 512) -> np.ndarray:
    """Exact sampled nearest-neighbour distances without scipy/open3d."""
    if not len(source) or not len(target):
        return np.empty((0,), dtype=np.float64)
    out = np.empty(len(source), dtype=np.float64)
    for i in range(0, len(source), chunk):
        q = source[i:i + chunk]
        # sample sizes are intentionally bounded, so dense squared distances are acceptable.
        d2 = ((q[:, None, :] - target[None, :, :]) ** 2).sum(axis=2)
        out[i:i + len(q)] = np.sqrt(np.min(d2, axis=1))
    return out


def heldout_geometry(source_means: np.ndarray, target_means: np.ndarray, T: np.ndarray,
                     *, samples: int = 4096) -> dict[str, float | int | None]:
    """Symmetric sampled NN evidence used only as a guard, not as a probability."""
    src = _deterministic_sample(source_means, samples, 4171)
    tgt = _deterministic_sample(target_means, samples, 7919)
    if len(src) < 64 or len(tgt) < 64:
        return {"samples_source": int(len(src)), "samples_target": int(len(tgt)), "median": None, "p90": None}
    moved = _transform_points(src, T)
    d_st = _nn_distances(moved, tgt)
    # Reverse direction uses inverse transform so both directions are measured in target units.
    Ti = np.linalg.inv(T)
    moved_tgt = _transform_points(tgt, Ti)
    d_ts_source_units = _nn_distances(moved_tgt, src)
    # SE3 is the default. For guarded Sim3 convert reverse distances back into target units.
    _, _, s = _decompose_sim3(T)
    d = np.concatenate((d_st, d_ts_source_units * s))
    return {
        "samples_source": int(len(src)),
        "samples_target": int(len(tgt)),
        "median": float(np.median(d)),
        "p90": float(np.quantile(d, 0.90)),
    }


def _tensor_json(value: Any) -> Any:
    try:
        import torch
        if isinstance(value, torch.Tensor):
            a = value.detach().cpu().numpy()
            return a.tolist() if a.ndim else float(a)
    except Exception:
        pass
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {str(k): _tensor_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_tensor_json(v) for v in value]
    if isinstance(value, (str, bool, int)) or value is None:
        return value
    x = _finite_float(value)
    return x if x is not None else str(value)


def _covariance_ok(info: dict[str, Any], dof: int) -> tuple[bool, dict[str, Any]]:
    raw = info.get("covariance")
    if raw is None:
        return False, {"available": False, "reason": "missing_or_singular"}
    try:
        import torch
        if isinstance(raw, torch.Tensor):
            C = raw.detach().cpu().numpy().astype(np.float64)
        else:
            C = np.asarray(raw, dtype=np.float64)
        if C.shape != (dof, dof) or not np.isfinite(C).all():
            return False, {"available": True, "reason": "invalid_shape_or_nonfinite"}
        C = 0.5 * (C + C.T)
        eig = np.linalg.eigvalsh(C)
        if eig.min() < -1e-10:
            return False, {"available": True, "reason": "not_psd", "min_eigenvalue": float(eig.min())}
        return True, {
            "available": True,
            "trace": float(np.trace(C)),
            "min_eigenvalue": float(eig.min()),
            "max_eigenvalue": float(eig.max()),
        }
    except Exception as exc:
        return False, {"available": True, "reason": f"covariance_parse_failed:{type(exc).__name__}"}


def evaluate_guard(T0: np.ndarray, T1: np.ndarray, initial_geom: dict[str, Any], refined_geom: dict[str, Any],
                   info: dict[str, Any], *, converged: bool, transform: str = "se3",
                   max_delta_rotation_deg: float = 6.0, max_delta_translation_fraction: float = 0.08,
                   target_extent: float = 1.0, max_geometry_regression: float = 0.05,
                   sim3_scale_tolerance: float = 0.04) -> dict[str, Any]:
    """Fail-closed acceptance policy for a SplatReg correction."""
    reasons: list[str] = []
    if not converged:
        reasons.append("solver_not_converged")
    if bool(info.get("ambiguous", False)):
        reasons.append("splatreg_ambiguous")

    cov_ok, cov_report = _covariance_ok(info, 6 if transform == "se3" else 7)
    if not cov_ok:
        reasons.append("covariance_unreliable")

    R0, t0, s0 = _decompose_sim3(T0)
    R1, t1, s1 = _decompose_sim3(T1)
    delta_R = R1 @ R0.T
    delta_rot = _rotation_deg(delta_R)
    delta_trans = float(np.linalg.norm(t1 - t0))
    extent = max(float(target_extent), 1e-9)
    delta_trans_frac = delta_trans / extent
    if delta_rot > max_delta_rotation_deg:
        reasons.append("correction_rotation_too_large")
    if delta_trans_frac > max_delta_translation_fraction:
        reasons.append("correction_translation_too_large")
    if transform == "se3":
        if abs(s1 - 1.0) > 5e-3:
            reasons.append("unexpected_se3_scale")
    else:
        if abs(s1 / max(s0, 1e-12) - 1.0) > sim3_scale_tolerance:
            reasons.append("sim3_scale_conflicts_metric_prior")

    i_med = _finite_float(initial_geom.get("median")); r_med = _finite_float(refined_geom.get("median"))
    i_p90 = _finite_float(initial_geom.get("p90")); r_p90 = _finite_float(refined_geom.get("p90"))
    if None in (i_med, r_med, i_p90, r_p90):
        reasons.append("insufficient_heldout_geometry")
        geom_gain = None
    else:
        geom_gain = float((i_med - r_med) / max(i_med, 1e-12))
        if r_med > i_med * (1.0 + max_geometry_regression):
            reasons.append("heldout_median_regressed")
        if r_p90 > i_p90 * (1.0 + max_geometry_regression):
            reasons.append("heldout_tail_regressed")
        # Do not accept meaningless motion merely because it passed bounds.
        if geom_gain < -max_geometry_regression:
            reasons.append("heldout_geometry_worse")

    return {
        "accepted": not reasons,
        "reasons": reasons,
        "delta_rotation_deg": float(delta_rot),
        "delta_translation": delta_trans,
        "delta_translation_fraction_of_target_extent": float(delta_trans_frac),
        "initial_scale": float(s0),
        "refined_scale": float(s1),
        "heldout_median_relative_gain": geom_gain,
        "covariance": cov_report,
    }


def refine_edge(target_ply: str | Path, source_ply: str | Path, pose_scale_json: str | Path,
                output_json: str | Path | None = None, *, transform: str = "se3",
                quality: str = "balanced", max_iters: int = 12, samples: int = 4096,
                device: str | None = None) -> dict[str, Any]:
    """Refine candidate(source)->anchor(target) from the accepted Sharp2 metric pose."""
    if transform not in ("se3", "sim3"):
        raise ValueError("transform must be se3 or sim3")
    pose_report = json.loads(Path(pose_scale_json).read_text(encoding="utf-8"))
    T0 = _rigid_from_pose_scale(pose_report)

    try:
        import torch
        from splatreg.api import register
        from splatreg.io import load_ply
    except ImportError as exc:
        raise RuntimeError("SplatReg is not installed in the Sharp2 worker; rerun setup.ps1") from exc

    dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
    target = load_ply(target_ply, device=dev)
    source = load_ply(source_ply, device=dev)
    if len(target) < 64 or len(source) < 64:
        raise ValueError("SplatReg refinement needs at least 64 Gaussians in each splat")

    target_np = target.means.detach().cpu().numpy().astype(np.float64, copy=False)
    source_np = source.means.detach().cpu().numpy().astype(np.float64, copy=False)
    good = np.isfinite(target_np).all(axis=1)
    if not good.any():
        raise ValueError("target splat has no finite Gaussian means")
    lo = np.quantile(target_np[good], 0.01, axis=0); hi = np.quantile(target_np[good], 0.99, axis=0)
    target_extent = float(np.linalg.norm(hi - lo))

    initial_geom = heldout_geometry(source_np, target_np, T0, samples=samples)
    T0_t = torch.as_tensor(T0, dtype=target.means.dtype, device=target.means.device)
    result = register(target, source, init=T0_t, transform=transform, quality=quality, max_iters=int(max_iters))
    T1 = result.T.detach().cpu().numpy().astype(np.float64)
    refined_geom = heldout_geometry(source_np, target_np, T1, samples=samples)
    info = dict(result.info or {})
    gate = evaluate_guard(T0, T1, initial_geom, refined_geom, info,
                          converged=bool(result.converged), transform=transform,
                          target_extent=target_extent)

    report = {
        "version": 1,
        "tool": "splatreg",
        "mode": "guarded_refinement",
        "target_ply": str(Path(target_ply).resolve()),
        "source_ply": str(Path(source_ply).resolve()),
        "pose_scale_report": str(Path(pose_scale_json).resolve()),
        "transform": transform,
        "quality": quality,
        "max_iters": int(max_iters),
        "accepted": bool(gate["accepted"]),
        "initial_transform_source_to_target": T0.tolist(),
        "refined_transform_source_to_target": T1.tolist(),
        "splatreg_scale": float(result.scale),
        "converged": bool(result.converged),
        "initial_heldout": initial_geom,
        "refined_heldout": refined_geom,
        "guard": gate,
        "splatreg_info": _tensor_json(info),
        "policy": "VGGT/RoMa/DP2 metric pose remains authoritative; SplatReg may only provide a small, independently validated correction.",
    }
    if output_json is not None:
        Path(output_json).write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return report


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target_ply")
    p.add_argument("source_ply")
    p.add_argument("pose_scale_json")
    p.add_argument("output_json")
    p.add_argument("--transform", choices=("se3", "sim3"), default="se3")
    p.add_argument("--quality", default="balanced")
    p.add_argument("--max-iters", type=int, default=12)
    p.add_argument("--samples", type=int, default=4096)
    p.add_argument("--device")
    a = p.parse_args(argv)
    r = refine_edge(a.target_ply, a.source_ply, a.pose_scale_json, a.output_json,
                    transform=a.transform, quality=a.quality, max_iters=a.max_iters,
                    samples=a.samples, device=a.device)
    print(json.dumps({"accepted": r["accepted"], "guard": r["guard"]}, indent=2))
    return 0 if r["accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

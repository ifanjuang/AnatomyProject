"""Convert validated RoMa-Omega pair matches into conservative COLMAP tracks.

Tracks are deliberately pairwise (length 2).  They are only used to constrain an
optional bundle-adjustment refinement initialized from VGGT-Omega.  They are not
used to run incremental SfM and are not treated as ground-truth geometry.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


def _camera_center(R: np.ndarray, t: np.ndarray) -> np.ndarray:
    return -R.T @ t


def _project(P: np.ndarray, xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    h = np.column_stack((xyz, np.ones(len(xyz)))) @ P.T
    z = h[:, 2]
    uv = h[:, :2] / np.maximum(z[:, None], 1e-12)
    return uv, z


def triangulate_pair(K1, R1, t1, K2, R2, t2, p1, p2,
                     *, max_reproj_px: float = 3.0,
                     min_parallax_deg: float = 0.5) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    K1 = np.asarray(K1, float); K2 = np.asarray(K2, float)
    R1 = np.asarray(R1, float); R2 = np.asarray(R2, float)
    t1 = np.asarray(t1, float); t2 = np.asarray(t2, float)
    p1 = np.asarray(p1, float); p2 = np.asarray(p2, float)
    if p1.shape != p2.shape or p1.ndim != 2 or p1.shape[1] != 2:
        raise ValueError("invalid pair matches")
    P1 = K1 @ np.column_stack((R1, t1))
    P2 = K2 @ np.column_stack((R2, t2))
    xyz = np.empty((len(p1), 3), np.float64)
    valid = np.zeros(len(p1), bool)
    for i, ((u1, v1), (u2, v2)) in enumerate(zip(p1, p2)):
        A = np.stack((u1 * P1[2] - P1[0], v1 * P1[2] - P1[1],
                      u2 * P2[2] - P2[0], v2 * P2[2] - P2[1]), axis=0)
        if not np.isfinite(A).all():
            continue
        _, _, vh = np.linalg.svd(A, full_matrices=False)
        h = vh[-1]
        if not np.isfinite(h).all() or abs(h[3]) < 1e-12:
            continue
        xyz[i] = h[:3] / h[3]
        valid[i] = True
    if not valid.any():
        return xyz, valid, np.full(len(p1), np.inf)

    q1, z1 = _project(P1, xyz)
    q2, z2 = _project(P2, xyz)
    err = np.maximum(np.linalg.norm(q1 - p1, axis=1), np.linalg.norm(q2 - p2, axis=1))
    c1 = _camera_center(R1, t1); c2 = _camera_center(R2, t2)
    a = xyz - c1; b = xyz - c2
    denom = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        cos = np.sum(a * b, axis=1) / denom
        parallax = np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))
    valid &= np.isfinite(xyz).all(1) & np.isfinite(err) & np.isfinite(parallax)
    valid &= (z1 > 0) & (z2 > 0) & (err <= float(max_reproj_px)) & (parallax >= float(min_parallax_deg))
    return xyz, valid, err


def _choose_spatial(points: np.ndarray, weights: np.ndarray, size: tuple[int, int], limit: int) -> np.ndarray:
    if len(points) <= limit:
        return np.arange(len(points), dtype=int)
    w, h = size
    cells = max(4, int(round(math.sqrt(max(limit, 1) / 2))))
    gx = np.clip((points[:, 0] / max(w, 1) * cells).astype(int), 0, cells - 1)
    gy = np.clip((points[:, 1] / max(h, 1) * cells).astype(int), 0, cells - 1)
    order = np.argsort(-weights, kind="stable")
    counts: dict[tuple[int, int], int] = {}
    chosen: list[int] = []
    per_cell = max(1, int(math.ceil(limit / max(cells * cells, 1))))
    for i in order:
        key = (int(gx[i]), int(gy[i]))
        if counts.get(key, 0) >= per_cell:
            continue
        counts[key] = counts.get(key, 0) + 1
        chosen.append(int(i))
        if len(chosen) >= limit:
            break
    if len(chosen) < limit:
        used = set(chosen)
        for i in order:
            if int(i) not in used:
                chosen.append(int(i))
                if len(chosen) >= limit:
                    break
    return np.asarray(chosen, dtype=int)


def _sample_rgb(path: str | Path, points: np.ndarray) -> np.ndarray:
    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"))
    h, w = rgb.shape[:2]
    x = np.clip(np.rint(points[:, 0]).astype(int), 0, w - 1)
    y = np.clip(np.rint(points[:, 1]).astype(int), 0, h - 1)
    return rgb[y, x]


def build_pairwise_tracks(images: list[str | Path], cameras: list[dict[str, Any]], graph: dict[str, Any],
                          *, max_tracks_per_edge: int = 512,
                          max_reproj_px: float = 3.0,
                          min_parallax_deg: float = 0.5) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    paths = [str(Path(x).resolve()) for x in images]
    if len(cameras) != len(paths):
        raise ValueError("camera/image count mismatch")
    tracks: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    for edge in graph.get("accepted_edges", []):
        dense = edge.get("dense")
        if not dense:
            reports.append({"a_index": edge["a_index"], "b_index": edge["b_index"], "accepted": False, "reason": "missing_dense_artifact"})
            continue
        with np.load(dense) as f:
            pa = np.asarray(f["kpts_anchor"], float)
            pb = np.asarray(f["kpts_candidate"], float)
            weights = np.asarray(f["weights"], float)
            inlier = np.asarray(f["inlier"]).astype(bool)
        finite = inlier & np.isfinite(pa).all(1) & np.isfinite(pb).all(1) & np.isfinite(weights) & (weights > 0)
        pa = pa[finite]; pb = pb[finite]; weights = np.clip(weights[finite], 1e-6, 1.0)
        a = int(edge["a_index"]); b = int(edge["b_index"])
        if not len(pa):
            reports.append({"a_index": a, "b_index": b, "accepted": False, "reason": "no_dense_inliers"})
            continue
        with Image.open(paths[a]) as im:
            size_a = im.size
        keep = _choose_spatial(pa, weights, size_a, int(max_tracks_per_edge))
        pa = pa[keep]; pb = pb[keep]; weights = weights[keep]
        ca, cb = cameras[a], cameras[b]
        xyz, good, err = triangulate_pair(ca["K"], ca["R"], ca["t"], cb["K"], cb["R"], cb["t"], pa, pb,
                                           max_reproj_px=max_reproj_px, min_parallax_deg=min_parallax_deg)
        ids = np.flatnonzero(good)
        colors = _sample_rgb(paths[a], pa[ids]) if len(ids) else np.empty((0, 3), np.uint8)
        for j, color in zip(ids, colors):
            tracks.append({
                "xyz": xyz[j].tolist(),
                "rgb": [int(x) for x in color],
                "error": float(err[j]),
                "weight": float(weights[j]),
                "observations": [
                    {"image_index": a, "xy": pa[j].tolist()},
                    {"image_index": b, "xy": pb[j].tolist()},
                ],
            })
        reports.append({"a_index": a, "b_index": b, "accepted": bool(len(ids) >= 16),
                        "input_inliers": int(len(pa)), "triangulated_tracks": int(len(ids)),
                        "median_reprojection_px": float(np.median(err[ids])) if len(ids) else None})
    return tracks, reports

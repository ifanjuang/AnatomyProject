from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="

CLASS_NAMES = [
    "Background","Apparel","Eyeglass","Face_Neck","Hair",
    "Left_Foot","Left_Hand","Left_Lower_Arm","Left_Lower_Leg","Left_Shoe",
    "Left_Sock","Left_Upper_Arm","Left_Upper_Leg","Lower_Clothing",
    "Right_Foot","Right_Hand","Right_Lower_Arm","Right_Lower_Leg","Right_Shoe",
    "Right_Sock","Right_Upper_Arm","Right_Upper_Leg","Torso","Upper_Clothing",
    "Lower_Lip","Upper_Lip","Lower_Teeth","Upper_Teeth","Tongue",
]


def emit(event: str, **payload) -> None:
    print(EVENT_PREFIX + json.dumps({"event": event, "time": time.time(), **payload}, separators=(",", ":")), flush=True)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--pointmap", required=True)
    p.add_argument("--pointmap-meta", default=None)
    p.add_argument("--segmentation", required=True)
    p.add_argument("--labels", required=True)
    p.add_argument("--normal", default=None)
    p.add_argument("--matting", default=None)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--foreground-prob-threshold", type=float, default=0.20)
    p.add_argument("--alpha-threshold", type=float, default=0.05)
    p.add_argument("--semantic-cut-confidence", type=float, default=0.70)
    p.add_argument("--edge-multiplier", type=float, default=8.0)
    p.add_argument("--normal-cut-degrees", type=float, default=80.0)
    return p.parse_args()


def resize_scalar(arr, h, w, cv2):
    if arr.shape[:2] == (h, w):
        return arr
    return cv2.resize(arr.astype("float32"), (w, h), interpolation=cv2.INTER_LINEAR)


def resize_labels(arr, h, w, cv2):
    if arr.shape[:2] == (h, w):
        return arr
    return cv2.resize(arr.astype("uint8"), (w, h), interpolation=cv2.INTER_NEAREST)


def resize_vec3(arr, h, w, cv2, np):
    if arr.shape[:2] != (h, w):
        out = cv2.resize(arr.astype("float32"), (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        out = arr.astype("float32")
    norm = np.linalg.norm(out, axis=2, keepdims=True)
    out = out / np.clip(norm, 1e-8, None)
    return out


def resize_probs(probs_chw, h, w, cv2, np):
    c = probs_chw.shape[0]
    if probs_chw.shape[1:] == (h, w):
        out = probs_chw.astype("float32")
    else:
        out = np.empty((c, h, w), dtype=np.float32)
        for i in range(c):
            out[i] = cv2.resize(probs_chw[i].astype("float32"), (w, h), interpolation=cv2.INTER_LINEAR)
    s = np.clip(out.sum(axis=0, keepdims=True), 1e-8, None)
    return out / s


def normalize_vec(v, np):
    return v / np.clip(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8, None)


def geometric_normals(xyz, np):
    safe = np.nan_to_num(xyz.astype(np.float32), copy=True)
    du = np.empty_like(safe)
    dv = np.empty_like(safe)
    du[:, 1:-1] = safe[:, 2:] - safe[:, :-2]
    du[:, 0] = safe[:, 1] - safe[:, 0]
    du[:, -1] = safe[:, -1] - safe[:, -2]
    dv[1:-1] = safe[2:] - safe[:-2]
    dv[0] = safe[1] - safe[0]
    dv[-1] = safe[-1] - safe[-2]
    n = np.cross(du, dv)
    return normalize_vec(n, np)


def semantic_compatibility(np):
    n = len(CLASS_NAMES)
    m = np.eye(n, dtype=bool)

    def allow(a, b):
        m[a, b] = True
        m[b, a] = True

    # Skin/body topology only. Clothing/accessories intentionally remain
    # separate shells so a jacket/watch/glasses cannot become body tissue.
    allow(3, 22)   # face/neck <-> torso
    allow(3, 24); allow(3, 25); allow(3, 26); allow(3, 27); allow(3, 28)
    for a in (24, 25, 26, 27, 28):
        for b in (24, 25, 26, 27, 28):
            allow(a, b)

    allow(6, 7); allow(7, 11); allow(11, 22)
    allow(5, 8); allow(8, 12); allow(12, 22)

    allow(15, 16); allow(16, 20); allow(20, 22)
    allow(14, 17); allow(17, 21); allow(21, 22)

    return m


def edge_metrics(p1, p2, n1, n2, l1, l2, c1, c2, compat, max_rel, normal_cos, sem_conf, np):
    zscale = 0.5 * (np.abs(p1[..., 2]) + np.abs(p2[..., 2]))
    rel = np.linalg.norm(p1 - p2, axis=-1) / np.clip(zscale, 1e-6, None)
    ndot = np.sum(n1 * n2, axis=-1)
    sem_bad = (~compat[l1, l2]) & (c1 >= sem_conf) & (c2 >= sem_conf)
    return (rel <= max_rel) & (ndot >= normal_cos) & (~sem_bad), rel


def main() -> int:
    args = parse_args()
    import cv2
    import numpy as np

    emit("phase", phase="load", progress=0.0)

    pm = np.load(args.pointmap)
    xyz = np.asarray(pm["xyz"], dtype=np.float32)
    h, w = xyz.shape[:2]
    provider_agreement = (
        np.asarray(pm["provider_agreement"], dtype=np.float32)
        if "provider_agreement" in pm
        else np.ones((h, w), dtype=np.float32)
    )
    if provider_agreement.shape != (h, w):
        provider_agreement = resize_scalar(provider_agreement, h, w, cv2)

    pointmap_meta = {}
    if args.pointmap_meta and Path(args.pointmap_meta).is_file():
        pointmap_meta = json.loads(Path(args.pointmap_meta).read_text(encoding="utf-8"))

    seg = np.load(args.segmentation)
    probs = resize_probs(np.asarray(seg["probabilities"]), h, w, cv2, np)
    entropy = resize_scalar(np.asarray(seg["entropy"]), h, w, cv2)
    labels = resize_labels(np.load(args.labels), h, w, cv2)

    maxprob = probs.max(axis=0)
    p_fg = 1.0 - probs[0]

    if args.matting and Path(args.matting).is_file():
        mat = np.load(args.matting)
        alpha = resize_scalar(np.asarray(mat["alpha"]), h, w, cv2)
        alpha = np.clip(alpha, 0.0, 1.0)
    else:
        alpha = np.ones((h, w), dtype=np.float32)

    n_geom = geometric_normals(xyz, np)

    if args.normal and Path(args.normal).is_file():
        normal_npz = np.load(args.normal)
        n_head = resize_vec3(np.asarray(normal_npz["xyz"]), h, w, cv2, np)
    else:
        n_head = n_geom.copy()

    finite = np.isfinite(xyz).all(axis=2)
    nonzero_depth = np.abs(xyz[..., 2]) > 1e-6
    foreground = (
        finite
        & nonzero_depth
        & (p_fg >= args.foreground_prob_threshold)
        & (alpha >= args.alpha_threshold)
        & (labels != 0)
    )

    # Resolve the global sign ambiguity of cross-product normals using the
    # independent Sapiens normal head.
    dots0 = np.sum(n_geom * n_head, axis=2)
    if np.any(foreground):
        median_dot = float(np.median(dots0[foreground]))
        geom_sign = 1.0 if median_dot >= 0.0 else -1.0
    else:
        geom_sign = 1.0
    n_geom *= geom_sign

    dot = np.clip(np.sum(n_geom * n_head, axis=2), -1.0, 1.0)
    normal_agreement = np.clip((dot + 1.0) * 0.5, 0.0, 1.0)

    # Keep macro geometry dominant. The independent normal head contributes
    # more only where it agrees with the pointmap-derived orientation.
    head_weight = 0.25 * normal_agreement[..., None]
    n_phys = normalize_vec((1.0 - head_weight) * n_geom + head_weight * n_head, np)

    emit("phase", phase="confidence", progress=0.25)

    # Estimate expected per-pixel 3D spacing in a perspective-invariant way:
    # edge length divided by local depth.
    ph1, ph2 = xyz[:, :-1], xyz[:, 1:]
    pv1, pv2 = xyz[:-1], xyz[1:]
    zh = 0.5 * (np.abs(ph1[..., 2]) + np.abs(ph2[..., 2]))
    zv = 0.5 * (np.abs(pv1[..., 2]) + np.abs(pv2[..., 2]))
    rel_h = np.linalg.norm(ph2 - ph1, axis=2) / np.clip(zh, 1e-6, None)
    rel_v = np.linalg.norm(pv2 - pv1, axis=2) / np.clip(zv, 1e-6, None)

    baseline_samples = []
    same_h = foreground[:, :-1] & foreground[:, 1:] & (labels[:, :-1] == labels[:, 1:])
    same_v = foreground[:-1] & foreground[1:] & (labels[:-1] == labels[1:])
    if np.any(same_h):
        baseline_samples.append(rel_h[same_h])
    if np.any(same_v):
        baseline_samples.append(rel_v[same_v])
    if baseline_samples:
        baseline = float(np.median(np.concatenate(baseline_samples)))
    else:
        baseline = 1.0 / max(h, w)
    baseline = max(baseline, 1e-6)

    local_rel = np.zeros((h, w), dtype=np.float32)
    local_rel[:, :-1] = np.maximum(local_rel[:, :-1], rel_h)
    local_rel[:, 1:] = np.maximum(local_rel[:, 1:], rel_h)
    local_rel[:-1] = np.maximum(local_rel[:-1], rel_v)
    local_rel[1:] = np.maximum(local_rel[1:], rel_v)
    c_local = np.exp(-np.maximum(0.0, local_rel / (baseline * 4.0) - 1.0))
    c_sem = np.sqrt(np.clip(maxprob, 0.0, 1.0))
    c_fg = np.sqrt(np.clip(p_fg * alpha, 0.0, 1.0))
    geometry_conf = np.clip(
        normal_agreement
        * c_local
        * c_sem
        * c_fg
        * np.sqrt(np.clip(provider_agreement, 0.0, 1.0)),
        0.0,
        1.0,
    )
    geometry_conf[~foreground] = 0.0

    emit("phase", phase="mesh", progress=0.5, foreground_pixels=int(foreground.sum()), baseline_rel_edge=baseline)

    compat = semantic_compatibility(np)
    normal_cos = math.cos(math.radians(args.normal_cut_degrees))
    max_rel = baseline * args.edge_multiplier

    # Horizontal, vertical and anti-diagonal edge validity.
    ok_h, _ = edge_metrics(
        xyz[:, :-1], xyz[:, 1:], n_phys[:, :-1], n_phys[:, 1:],
        labels[:, :-1], labels[:, 1:], maxprob[:, :-1], maxprob[:, 1:],
        compat, max_rel, normal_cos, args.semantic_cut_confidence, np
    )
    ok_h &= foreground[:, :-1] & foreground[:, 1:]

    ok_v, _ = edge_metrics(
        xyz[:-1], xyz[1:], n_phys[:-1], n_phys[1:],
        labels[:-1], labels[1:], maxprob[:-1], maxprob[1:],
        compat, max_rel, normal_cos, args.semantic_cut_confidence, np
    )
    ok_v &= foreground[:-1] & foreground[1:]

    ok_d, _ = edge_metrics(
        xyz[:-1, 1:], xyz[1:, :-1], n_phys[:-1, 1:], n_phys[1:, :-1],
        labels[:-1, 1:], labels[1:, :-1], maxprob[:-1, 1:], maxprob[1:, :-1],
        compat, max_rel * math.sqrt(2.0), normal_cos, args.semantic_cut_confidence, np
    )
    ok_d &= foreground[:-1, 1:] & foreground[1:, :-1]

    index_map = np.full((h, w), -1, dtype=np.int32)
    index_map[foreground] = np.arange(int(foreground.sum()), dtype=np.int32)

    a = index_map[:-1, :-1]
    b = index_map[:-1, 1:]
    c = index_map[1:, :-1]
    d = index_map[1:, 1:]

    tri1_ok = (a >= 0) & (b >= 0) & (c >= 0) & ok_h[:-1] & ok_v[:, :-1] & ok_d
    tri2_ok = (b >= 0) & (d >= 0) & (c >= 0) & ok_v[:, 1:] & ok_h[1:] & ok_d

    tri1 = np.stack([a[tri1_ok], b[tri1_ok], c[tri1_ok]], axis=1)
    tri2 = np.stack([b[tri2_ok], d[tri2_ok], c[tri2_ok]], axis=1)
    faces = np.concatenate([tri1, tri2], axis=0).astype(np.int32)

    # Keep triangle winding consistent with the final geometric-normal sign.
    if geom_sign < 0 and len(faces):
        faces[:, [1, 2]] = faces[:, [2, 1]]

    yy, xx = np.nonzero(foreground)
    u = xx.astype(np.float32) / max(1, w - 1)
    v = yy.astype(np.float32) / max(1, h - 1)
    uv = np.stack([u, v], axis=1)

    probs_hwc = np.moveaxis(probs, 0, -1)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_dir / "surface_mesh.npz",
        vertices=xyz[foreground].astype(np.float32),
        faces=faces,
        uv_source_top_left=uv.astype(np.float32),
        normal_phys=n_phys[foreground].astype(np.float16),
        normal_geom=n_geom[foreground].astype(np.float16),
        normal_sapiens=n_head[foreground].astype(np.float16),
        normal_agreement=normal_agreement[foreground].astype(np.float16),
        geometry_confidence=geometry_conf[foreground].astype(np.float16),
        provider_agreement=provider_agreement[foreground].astype(np.float16),
        semantic_label=labels[foreground].astype(np.uint8),
        semantic_probabilities=probs_hwc[foreground].astype(np.float16),
        semantic_entropy=entropy[foreground].astype(np.float16),
        alpha=alpha[foreground].astype(np.float16),
        source_grid_xy=np.stack([xx, yy], axis=1).astype(np.int16),
    )

    meta = {
        "schema": "sphysics.surface_mesh.v1",
        "source_representation": pointmap_meta.get(
            "source_representation",
            "Observed camera-space XYZ raster",
        ),
        "geometry_engine": pointmap_meta.get("geometry_engine"),
        "metric_source": pointmap_meta.get("metric_source"),
        "raster_size_hw": [int(h), int(w)],
        "vertex_count": int(foreground.sum()),
        "triangle_count": int(len(faces)),
        "uv_convention": "u right, v down, source-image normalized, top-left origin",
        "class_names": CLASS_NAMES,
        "geometry_normal_sign": geom_sign,
        "baseline_relative_edge": baseline,
        "edge_relative_threshold": max_rel,
        "semantic_cut_confidence": args.semantic_cut_confidence,
        "normal_cut_degrees": args.normal_cut_degrees,
        "topology_note": "High-confidence incompatible semantic contacts are cut. Clothing/accessory classes remain separate shells from body skin by design.",
        "physics_note": "normal_phys is macro surface orientation. High-frequency render normal refinement must not overwrite it.",
    }
    (output_dir / "surface_mesh_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    emit("phase", phase="mesh", progress=1.0, vertices=meta["vertex_count"], triangles=meta["triangle_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="

# Sapiens2 29-class labels.
BG = 0
APPAREL = 1
EYEGLASS = 2
FACE = 3
HAIR = 4
L_FOOT = 5
L_HAND = 6
L_LOWER_ARM = 7
L_LOWER_LEG = 8
L_SHOE = 9
L_SOCK = 10
L_UPPER_ARM = 11
L_UPPER_LEG = 12
LOWER_CLOTHING = 13
R_FOOT = 14
R_HAND = 15
R_LOWER_ARM = 16
R_LOWER_LEG = 17
R_SHOE = 18
R_SOCK = 19
R_UPPER_ARM = 20
R_UPPER_LEG = 21
TORSO = 22
UPPER_CLOTHING = 23
LOWER_LIP = 24
UPPER_LIP = 25
LOWER_TEETH = 26
UPPER_TEETH = 27
TONGUE = 28


def emit(event: str, **payload) -> None:
    print(
        EVENT_PREFIX
        + json.dumps({"event": event, "time": time.time(), **payload}, separators=(",", ":")),
        flush=True,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--surface", required=True)
    p.add_argument("--surface-meta", required=True)
    p.add_argument("--mhr-final", required=True)
    p.add_argument("--pose-mhr70", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--pose-score-threshold", type=float, default=0.20)
    p.add_argument("--sample-radius", type=int, default=3)
    p.add_argument("--irls-iters", type=int, default=8)
    return p.parse_args()


def weighted_lstsq_1d(x, y, w, np):
    A = np.stack([x, np.ones_like(x)], axis=1)
    sw = np.sqrt(np.clip(w, 1e-12, None))[:, None]
    Aw = A * sw
    yw = y[:, None] * sw
    beta, *_ = np.linalg.lstsq(Aw, yw, rcond=None)
    return float(beta[0, 0]), float(beta[1, 0])


def robust_line_fit(x, y, base_w, np, iterations=6):
    w = np.clip(base_w.astype(np.float64), 1e-8, None)
    slope, intercept = weighted_lstsq_1d(x, y, w, np)
    for _ in range(iterations):
        residual = y - (slope * x + intercept)
        active = base_w > 0
        if not np.any(active):
            break
        med = float(np.median(residual[active]))
        mad = float(np.median(np.abs(residual[active] - med)))
        sigma = max(1e-3, 1.4826 * mad)
        cutoff = max(1.0, 2.5 * sigma)
        robust = np.ones_like(residual, dtype=np.float64)
        abs_r = np.abs(residual)
        large = abs_r > cutoff
        robust[large] = cutoff / np.clip(abs_r[large], 1e-12, None)
        w = base_w * robust
        slope, intercept = weighted_lstsq_1d(x, y, w, np)

    residual = y - (slope * x + intercept)
    rmse = math.sqrt(float(np.sum(w * residual * residual) / max(np.sum(w), 1e-12)))
    return slope, intercept, rmse, w


def fit_pointmap_intrinsics(vertices, uv, confidence, source_w, source_h, np):
    z = vertices[:, 2]
    valid = (
        np.isfinite(vertices).all(axis=1)
        & np.isfinite(uv).all(axis=1)
        & (z > 1e-6)
        & (confidence > 0.02)
    )
    idx = np.nonzero(valid)[0]
    if len(idx) < 100:
        raise RuntimeError(f"Too few valid Pointmap vertices to fit camera intrinsics: {len(idx)}")

    # Deterministic thinning keeps the fit cheap while preserving the full image.
    max_samples = 100_000
    if len(idx) > max_samples:
        step = int(math.ceil(len(idx) / max_samples))
        idx = idx[::step]

    p = vertices[idx].astype(np.float64)
    uv_s = uv[idx].astype(np.float64)
    w = np.clip(confidence[idx].astype(np.float64), 0.02, 1.0)

    u_px = uv_s[:, 0] * max(1, source_w - 1)
    v_px = uv_s[:, 1] * max(1, source_h - 1)
    x_over_z = p[:, 0] / p[:, 2]
    y_over_z = p[:, 1] / p[:, 2]

    fx, cx, rmse_u, wu = robust_line_fit(x_over_z, u_px, w, np)
    fy, cy, rmse_v, wv = robust_line_fit(y_over_z, v_px, w, np)
    rmse = math.sqrt(0.5 * (rmse_u * rmse_u + rmse_v * rmse_v))

    return {
        "fx": fx,
        "fy": fy,
        "cx": cx,
        "cy": cy,
        "rmse_px": rmse,
        "samples": int(len(idx)),
        "positive_focal": bool(fx > 0 and fy > 0),
    }


def expected_semantic_weight(name: str, label: int) -> float:
    n = name.lower()

    # Face/neck landmarks.
    if any(k in n for k in ("nose", "eye", "ear", "neck")):
        if label in {FACE, LOWER_LIP, UPPER_LIP, LOWER_TEETH, UPPER_TEETH, TONGUE}:
            return 1.0
        if label == HAIR:
            return 0.20
        return 0.03

    side_left = n.startswith("left_")
    side_right = n.startswith("right_")

    if "shoulder" in n or "acromion" in n:
        skin = {L_UPPER_ARM, TORSO} if side_left else {R_UPPER_ARM, TORSO}
        if label in skin:
            return 1.0
        if label == UPPER_CLOTHING:
            return 0.20
        return 0.03

    if any(k in n for k in ("elbow", "olecranon", "cubital_fossa")):
        skin = {L_UPPER_ARM, L_LOWER_ARM} if side_left else {R_UPPER_ARM, R_LOWER_ARM}
        if label in skin:
            return 1.0
        if label == UPPER_CLOTHING:
            return 0.18
        return 0.03

    if "hip" in n:
        skin = {L_UPPER_LEG, TORSO} if side_left else {R_UPPER_LEG, TORSO}
        if label in skin:
            return 1.0
        if label in {LOWER_CLOTHING, UPPER_CLOTHING}:
            return 0.15
        return 0.03

    if "knee" in n:
        skin = {L_UPPER_LEG, L_LOWER_LEG} if side_left else {R_UPPER_LEG, R_LOWER_LEG}
        if label in skin:
            return 1.0
        if label == LOWER_CLOTHING:
            return 0.15
        return 0.03

    if "ankle" in n:
        skin = {L_LOWER_LEG, L_FOOT} if side_left else {R_LOWER_LEG, R_FOOT}
        if label in skin:
            return 1.0
        sock = L_SOCK if side_left else R_SOCK
        shoe = L_SHOE if side_left else R_SHOE
        if label in {sock, shoe}:
            return 0.12
        return 0.03

    if any(k in n for k in ("toe", "heel")):
        foot = L_FOOT if side_left else R_FOOT
        sock = L_SOCK if side_left else R_SOCK
        shoe = L_SHOE if side_left else R_SHOE
        if label == foot:
            return 1.0
        if label in {sock, shoe}:
            return 0.12
        return 0.03

    if any(k in n for k in ("wrist", "thumb", "index", "middle", "ring", "pinky")):
        hand = L_HAND if side_left else R_HAND
        lower_arm = L_LOWER_ARM if side_left else R_LOWER_ARM
        if label in {hand, lower_arm}:
            return 1.0
        if label in {UPPER_CLOTHING, APPAREL}:
            return 0.10
        return 0.02

    return 0.05 if label != BG else 0.0


def build_surface_grids(surface, raster_h, raster_w, np):
    xyz_grid = np.full((raster_h, raster_w, 3), np.nan, dtype=np.float32)
    conf_grid = np.zeros((raster_h, raster_w), dtype=np.float32)
    label_grid = np.zeros((raster_h, raster_w), dtype=np.uint8)

    xy = np.asarray(surface["source_grid_xy"], dtype=np.int64)
    vertices = np.asarray(surface["vertices"], dtype=np.float32)
    conf = np.asarray(surface["geometry_confidence"], dtype=np.float32)
    labels = np.asarray(surface["semantic_label"], dtype=np.uint8)

    x = xy[:, 0]
    y = xy[:, 1]
    inside = (x >= 0) & (x < raster_w) & (y >= 0) & (y < raster_h)
    xyz_grid[y[inside], x[inside]] = vertices[inside]
    conf_grid[y[inside], x[inside]] = conf[inside]
    label_grid[y[inside], x[inside]] = labels[inside]
    return xyz_grid, conf_grid, label_grid


def sample_surface_at_uv(
    uv,
    name,
    xyz_grid,
    conf_grid,
    label_grid,
    radius,
    np,
):
    h, w = conf_grid.shape
    xf = float(uv[0]) * max(1, w - 1)
    yf = float(uv[1]) * max(1, h - 1)
    x0 = int(round(xf))
    y0 = int(round(yf))

    best = None
    best_score = -1.0
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            x = x0 + dx
            y = y0 + dy
            if x < 0 or y < 0 or x >= w or y >= h:
                continue
            p = xyz_grid[y, x]
            if not np.isfinite(p).all() or p[2] <= 1e-6:
                continue
            geometry = float(conf_grid[y, x])
            if geometry <= 0.0:
                continue
            label = int(label_grid[y, x])
            sem = expected_semantic_weight(name, label)
            dist = math.hypot(float(x) - xf, float(y) - yf)
            proximity = math.exp(-0.5 * (dist / max(1.0, radius * 0.75)) ** 2)
            score = geometry * max(0.02, sem) * proximity
            if score > best_score:
                best_score = score
                best = (p.copy(), geometry, label, sem, x, y)
    return best


def weighted_umeyama(src, dst, weights, np):
    w = np.clip(weights.astype(np.float64), 0.0, None)
    total = float(w.sum())
    if total <= 1e-12:
        raise RuntimeError("Zero weights in similarity fit")
    w = w / total

    x = src.astype(np.float64)
    y = dst.astype(np.float64)
    mx = np.sum(x * w[:, None], axis=0)
    my = np.sum(y * w[:, None], axis=0)
    xc = x - mx
    yc = y - my

    cov = (yc * w[:, None]).T @ xc
    U, svals, Vt = np.linalg.svd(cov)
    correction = np.eye(3)
    if np.linalg.det(U @ Vt) < 0:
        correction[-1, -1] = -1.0
    R = U @ correction @ Vt

    var_x = float(np.sum(w * np.sum(xc * xc, axis=1)))
    if var_x <= 1e-12:
        raise RuntimeError("Degenerate source geometry in similarity fit")
    scale = float(np.sum(svals * np.diag(correction)) / var_x)
    if not np.isfinite(scale) or scale <= 0:
        raise RuntimeError(f"Invalid similarity scale: {scale}")

    t = my - scale * (R @ mx)
    pred = scale * (x @ R.T) + t
    residual = np.linalg.norm(pred - y, axis=1)
    return scale, R, t, residual


def robust_similarity(src, dst, base_w, np, iterations=8):
    w = np.clip(base_w.astype(np.float64), 0.0, None)
    if np.count_nonzero(w > 0) < 4:
        raise RuntimeError("Need at least four weighted 3D correspondences")

    state = None
    for _ in range(iterations):
        scale, R, t, residual = weighted_umeyama(src, dst, w, np)
        active = w > 0
        med = float(np.median(residual[active]))
        mad = float(np.median(np.abs(residual[active] - med)))
        sigma = max(1e-5, 1.4826 * mad)
        cutoff = max(0.005, 2.5 * sigma)
        robust = np.ones_like(residual)
        large = residual > cutoff
        robust[large] = cutoff / np.clip(residual[large], 1e-12, None)
        w = base_w * robust
        state = (scale, R, t, residual, w)

    assert state is not None
    return state


def rotation_angle_deg(R, np):
    value = float((np.trace(R) - 1.0) * 0.5)
    value = min(1.0, max(-1.0, value))
    return math.degrees(math.acos(value))


def apply_similarity(points, scale, R, t, np):
    p = np.asarray(points, dtype=np.float64)
    return (scale * (p @ R.T) + t).astype(np.float32)


def project_points(points, intr, np):
    p = np.asarray(points, dtype=np.float64)
    z = p[:, 2]
    uv = np.full((len(p), 2), np.nan, dtype=np.float64)
    good = z > 1e-8
    uv[good, 0] = intr["fx"] * p[good, 0] / z[good] + intr["cx"]
    uv[good, 1] = intr["fy"] * p[good, 1] / z[good] + intr["cy"]
    return uv


def main() -> int:
    args = parse_args()
    import numpy as np

    emit("phase", phase="load", progress=0.0)
    surface = np.load(args.surface)
    surface_meta = json.loads(Path(args.surface_meta).read_text(encoding="utf-8"))
    mhr = np.load(args.mhr_final)
    pose = json.loads(Path(args.pose_mhr70).read_text(encoding="utf-8"))

    source_h, source_w = [int(x) for x in pose["source_size_hw"]]
    raster_h, raster_w = [int(x) for x in surface_meta["raster_size_hw"]]

    vertices = np.asarray(surface["vertices"], dtype=np.float32)
    uv = np.asarray(surface["uv_source_top_left"], dtype=np.float32)
    confidence = np.asarray(surface["geometry_confidence"], dtype=np.float32)

    intr = fit_pointmap_intrinsics(vertices, uv, confidence, source_w, source_h, np)
    emit(
        "camera_fit",
        fx=intr["fx"],
        fy=intr["fy"],
        cx=intr["cx"],
        cy=intr["cy"],
        rmse_px=intr["rmse_px"],
        samples=intr["samples"],
    )

    xyz_grid, conf_grid, label_grid = build_surface_grids(surface, raster_h, raster_w, np)

    names = list(pose["names"])
    target_xy = np.asarray(pose["keypoints_xy"], dtype=np.float32)
    pose_scores = np.asarray(pose["scores"], dtype=np.float32)
    if len(names) != 70 or target_xy.shape != (70, 2) or pose_scores.shape != (70,):
        raise RuntimeError("Invalid MHR70 pose payload")

    mhr_keypoints = np.asarray(mhr["keypoints3d_mhr70"], dtype=np.float32)
    cam_t = np.asarray(mhr["camera_translation"], dtype=np.float32).reshape(3)
    mhr_camera = mhr_keypoints + cam_t[None, :]

    src_corr = []
    dst_corr = []
    base_weights = []
    corr_meta = []

    for i, name in enumerate(names):
        score = float(pose_scores[i])
        if score < args.pose_score_threshold:
            continue
        u = float(target_xy[i, 0]) / max(1, source_w - 1)
        v = float(target_xy[i, 1]) / max(1, source_h - 1)
        if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
            continue

        sample = sample_surface_at_uv(
            (u, v),
            name,
            xyz_grid,
            conf_grid,
            label_grid,
            args.sample_radius,
            np,
        )
        if sample is None:
            continue

        point, geom_conf, label, sem_weight, sx, sy = sample
        pose_w = max(0.0, min(1.0, (score - args.pose_score_threshold) / max(1e-6, 1.0 - args.pose_score_threshold)))
        weight = pose_w * max(0.02, float(geom_conf)) * max(0.02, float(sem_weight))
        if weight <= 1e-5:
            continue

        src_corr.append(mhr_camera[i])
        dst_corr.append(point)
        base_weights.append(weight)
        corr_meta.append(
            {
                "index": i,
                "name": name,
                "pose_score": score,
                "geometry_confidence": float(geom_conf),
                "semantic_label": int(label),
                "semantic_weight": float(sem_weight),
                "base_weight": float(weight),
                "sample_grid_xy": [int(sx), int(sy)],
            }
        )

    if len(src_corr) < 4:
        raise RuntimeError(f"Only {len(src_corr)} usable MHR/Pointmap 3D correspondences")

    src_corr = np.asarray(src_corr, dtype=np.float64)
    dst_corr = np.asarray(dst_corr, dtype=np.float64)
    base_weights = np.asarray(base_weights, dtype=np.float64)

    emit("phase", phase="similarity_fit", progress=0.25, correspondences=int(len(src_corr)))
    scale, R, t, residual, final_weights = robust_similarity(
        src_corr,
        dst_corr,
        base_weights,
        np,
        iterations=args.irls_iters,
    )

    pred_corr = apply_similarity(src_corr, scale, R, t, np)
    final_weight_sum = max(float(final_weights.sum()), 1e-12)
    rmse_3d = math.sqrt(
        float(np.sum(final_weights * np.sum((pred_corr - dst_corr) ** 2, axis=1)) / final_weight_sum)
    )

    center = np.average(dst_corr, axis=0, weights=np.clip(final_weights, 1e-12, None))
    body_radius = float(np.sqrt(np.average(np.sum((dst_corr - center) ** 2, axis=1), weights=np.clip(final_weights, 1e-12, None))))
    relative_rmse = rmse_3d / max(body_radius, 1e-6)

    # Reprojection under the camera inferred directly from the Sapiens pointmap.
    aligned_all_kp = apply_similarity(mhr_camera, scale, R, t, np)
    aligned_uv = project_points(aligned_all_kp, intr, np)
    pose_valid = pose_scores >= args.pose_score_threshold
    if np.any(pose_valid):
        repro_residual = np.linalg.norm(aligned_uv[pose_valid] - target_xy[pose_valid], axis=1)
        repro_rmse = float(np.sqrt(np.nanmean(repro_residual ** 2)))
    else:
        repro_rmse = float("nan")

    rotation_deg = rotation_angle_deg(R, np)

    for meta, res, fw in zip(corr_meta, residual.tolist(), final_weights.tolist()):
        meta["residual_3d"] = float(res)
        meta["final_weight"] = float(fw)

    mhr_vertices_camera = np.asarray(mhr["vertices_camera"], dtype=np.float32)
    mhr_joints_camera = np.asarray(mhr["joint_coords_camera"], dtype=np.float32)
    aligned_vertices = apply_similarity(mhr_vertices_camera, scale, R, t, np)
    aligned_joints = apply_similarity(mhr_joints_camera, scale, R, t, np)

    quality_flags = []
    diag = math.hypot(source_w, source_h)
    if not intr["positive_focal"]:
        quality_flags.append("pointmap_negative_focal_fit")
    if intr["rmse_px"] / max(diag, 1.0) > 0.005:
        quality_flags.append("pointmap_projection_residual_high")
    if relative_rmse > 0.08:
        quality_flags.append("mhr_pointmap_alignment_residual_high")
    if rotation_deg > 35.0:
        quality_flags.append("mhr_pointmap_rotation_large")
    if scale < 0.25 or scale > 4.0:
        quality_flags.append("mhr_pointmap_scale_suspicious")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_dir / "geometry_alignment.npz",
        scale=np.asarray([scale], dtype=np.float64),
        rotation=R.astype(np.float64),
        translation=t.astype(np.float64),
        pointmap_intrinsics=np.asarray(
            [[intr["fx"], 0.0, intr["cx"]], [0.0, intr["fy"], intr["cy"]], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        ),
        mhr_vertices_sapiens_camera=aligned_vertices,
        mhr_joints_sapiens_camera=aligned_joints,
        mhr_keypoints70_sapiens_camera=aligned_all_kp.astype(np.float32),
        mhr_keypoints70_reprojected=aligned_uv.astype(np.float32),
        correspondence_mhr=src_corr.astype(np.float32),
        correspondence_pointmap=dst_corr.astype(np.float32),
        correspondence_base_weight=base_weights.astype(np.float32),
        correspondence_final_weight=final_weights.astype(np.float32),
        correspondence_residual=residual.astype(np.float32),
        faces=np.asarray(mhr["faces"]),
    )

    meta = {
        "schema": "sphysics.geometry_alignment.v1",
        "source_size_hw": [source_h, source_w],
        "pointmap_camera": intr,
        "similarity_mhr_camera_to_sapiens_camera": {
            "scale": scale,
            "rotation": R.tolist(),
            "translation": t.tolist(),
            "rotation_angle_deg_from_identity": rotation_deg,
        },
        "correspondence_count": int(len(src_corr)),
        "weighted_rmse_3d": rmse_3d,
        "relative_rmse_3d": relative_rmse,
        "aligned_reprojection_rmse_px": repro_rmse,
        "quality": "ok" if not quality_flags else "warning",
        "quality_flags": quality_flags,
        "correspondences": corr_meta,
        "notes": [
            "Sapiens Pointmap camera intrinsics are fitted from its own XYZ-to-source-pixel relation rather than assumed.",
            "MHR->Sapiens alignment is a robust proper Sim(3) fitted from confidence-weighted MHR70/Pointmap correspondences.",
            "Clothing/shoe/sock samples receive low semantic weight; unrelated self-occlusion samples are downweighted and IRLS suppresses remaining outliers.",
            "This alignment places the MHR structural prior into Sapiens camera space; it does not deform MHR to match outer clothing.",
        ],
    }
    (output_dir / "geometry_alignment.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    emit(
        "alignment_complete",
        correspondences=int(len(src_corr)),
        scale=scale,
        rotation_deg=rotation_deg,
        rmse_3d=rmse_3d,
        relative_rmse_3d=relative_rmse,
        reprojection_rmse_px=repro_rmse,
        quality=meta["quality"],
        flags=quality_flags,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

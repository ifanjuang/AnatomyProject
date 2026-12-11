from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="


def emit(event: str, **payload) -> None:
    print(EVENT_PREFIX + json.dumps({"event": event, "time": time.time(), **payload}, separators=(",", ":")), flush=True)


def vram_event(torch, stage: str) -> None:
    if not torch.cuda.is_available():
        return
    try:
        free_b, total_b = torch.cuda.mem_get_info()
        emit("vram", stage=stage, free_bytes=int(free_b), total_bytes=int(total_b))
    except Exception:
        pass


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--mhr-model", required=True, help="MHR TorchScript model (mhr_model.pt)")
    p.add_argument("--mhr-init", required=True)
    p.add_argument("--pose-mhr70", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--steps", type=int, default=80)
    p.add_argument("--lr", type=float, default=0.02)
    p.add_argument("--score-threshold", type=float, default=0.25)
    p.add_argument("--optimize-identity", action="store_true")
    p.add_argument("--pose-prior-weight", type=float, default=1e-3)
    p.add_argument("--identity-prior-weight", type=float, default=1e-4)
    p.add_argument("--camera-prior-weight", type=float, default=1e-2)
    return p.parse_args()


def project(points, cam_t, focal, image_w: int, image_h: int, torch):
    p = points + cam_t[:, None, :]
    z = p[..., 2:3].clamp_min(1e-5)
    xy = p[..., :2] * focal.reshape(-1, 1, 1)
    center = torch.tensor([image_w / 2.0, image_h / 2.0], device=p.device, dtype=p.dtype)
    return xy / z + center.reshape(1, 1, 2)


def evaluate_mhr(mhr_model, identity, model_params, expr, mapping70, cam_t, focal, image_w, image_h, torch):
    vertices_raw, skeleton_state = mhr_model(identity, model_params, expr)
    if skeleton_state.shape[-1] < 7:
        raise RuntimeError(f"Unexpected MHR skeleton state shape: {tuple(skeleton_state.shape)}")

    vertices = vertices_raw / 100.0
    joint_coords = skeleton_state[..., :3] / 100.0

    # Match the camera-axis conversion used by SAM 3D Body's MHR head.
    vertices_cam_axes = vertices.clone()
    joints_cam_axes = joint_coords.clone()
    vertices_cam_axes[..., 1:3] *= -1
    joints_cam_axes[..., 1:3] *= -1

    combined = torch.cat([vertices_cam_axes, joints_cam_axes], dim=1)
    if mapping70.shape[1] != combined.shape[1]:
        raise RuntimeError(
            f"MHR70 mapping width {mapping70.shape[1]} does not match vertices+joints {combined.shape[1]}"
        )
    keypoints3d = torch.einsum("kv,bvc->bkc", mapping70, combined)
    keypoints2d = project(keypoints3d, cam_t, focal, image_w, image_h, torch)
    return vertices_cam_axes, joints_cam_axes, skeleton_state, keypoints3d, keypoints2d


def weighted_reprojection_loss(pred_xy, target_xy, weights, image_diag, torch):
    import torch.nn.functional as F

    residual = (pred_xy - target_xy) / image_diag
    per_coord = F.smooth_l1_loss(
        residual,
        torch.zeros_like(residual),
        beta=0.005,
        reduction="none",
    )
    per_point = per_coord.sum(dim=-1)
    return (per_point * weights).sum() / weights.sum().clamp_min(1e-6)


def rmse_pixels(pred_xy, target_xy, weights, torch):
    sq = ((pred_xy - target_xy) ** 2).sum(dim=-1)
    return torch.sqrt((sq * weights).sum() / weights.sum().clamp_min(1e-6))


def main() -> int:
    args = parse_args()

    import numpy as np
    import torch

    device = torch.device(args.device)
    init_npz = np.load(args.mhr_init)
    pose = json.loads(Path(args.pose_mhr70).read_text(encoding="utf-8"))

    required = ["shape_params", "expr_params", "mhr_model_params", "pred_cam_t", "focal_length", "keypoint_mapping70", "faces"]
    missing = [key for key in required if key not in init_npz]
    if missing:
        raise RuntimeError(f"MHR init is missing fields: {missing}")

    target_np = np.asarray(pose["keypoints_xy"], dtype=np.float32)
    scores_np = np.asarray(pose["scores"], dtype=np.float32)
    if target_np.shape != (70, 2) or scores_np.shape != (70,):
        raise RuntimeError(f"Unexpected MHR70 prompt shapes: {target_np.shape}, {scores_np.shape}")

    image_h, image_w = [int(x) for x in pose["source_size_hw"]]
    image_diag = float(math.hypot(image_w, image_h))

    identity0 = torch.as_tensor(init_npz["shape_params"], dtype=torch.float32, device=device).reshape(1, -1)
    model0 = torch.as_tensor(init_npz["mhr_model_params"], dtype=torch.float32, device=device).reshape(1, -1)
    expr0 = torch.as_tensor(init_npz["expr_params"], dtype=torch.float32, device=device).reshape(1, -1)
    cam0 = torch.as_tensor(init_npz["pred_cam_t"], dtype=torch.float32, device=device).reshape(1, 3)
    focal = torch.as_tensor(init_npz["focal_length"], dtype=torch.float32, device=device).reshape(1)
    mapping70 = torch.as_tensor(init_npz["keypoint_mapping70"], dtype=torch.float32, device=device)
    target = torch.as_tensor(target_np, dtype=torch.float32, device=device).reshape(1, 70, 2)
    scores = torch.as_tensor(scores_np, dtype=torch.float32, device=device).reshape(1, 70)

    weights = ((scores - args.score_threshold) / max(1e-6, 1.0 - args.score_threshold)).clamp(0.0, 1.0)
    active = int((weights > 0).sum().item())
    if active < 8:
        raise RuntimeError(f"Only {active} MHR70 keypoints pass the score threshold; need at least 8")

    emit("phase", phase="load_mhr", progress=0.0)
    vram_event(torch, "before_load")
    mhr_model = torch.jit.load(args.mhr_model, map_location=device)
    mhr_model.eval()
    for parameter in mhr_model.parameters():
        parameter.requires_grad_(False)
    vram_event(torch, "after_load")
    emit("phase", phase="load_mhr", progress=1.0)

    delta_model = torch.nn.Parameter(torch.zeros_like(model0))
    delta_cam = torch.nn.Parameter(torch.zeros_like(cam0))
    parameters = [delta_model, delta_cam]

    delta_identity = None
    if args.optimize_identity:
        delta_identity = torch.nn.Parameter(torch.zeros_like(identity0))
        parameters.append(delta_identity)

    # MHR parameter layout from SAM 3D Body:
    # [global translation(3), global rotation+pose(133), scales(68)] = 204.
    # Keep global translation and scales fixed. Camera translation is optimized
    # separately in the projection model.
    model_mask = torch.zeros_like(model0)
    model_mask[:, 3:136] = 1.0

    optimizer = torch.optim.Adam(parameters, lr=args.lr)

    with torch.no_grad():
        _, _, _, _, pred2d_before = evaluate_mhr(
            mhr_model, identity0, model0, expr0, mapping70, cam0, focal, image_w, image_h, torch
        )
        rmse_before = float(rmse_pixels(pred2d_before, target, weights, torch).item())

    emit("phase", phase="refine", progress=0.0, active_keypoints=active, rmse_px=rmse_before)

    best_loss = float("inf")
    best_state = None

    for step in range(args.steps):
        optimizer.zero_grad(set_to_none=True)
        model_params = model0 + delta_model * model_mask
        identity = identity0 if delta_identity is None else identity0 + delta_identity
        cam_t = cam0 + delta_cam

        _, _, _, _, pred2d = evaluate_mhr(
            mhr_model, identity, model_params, expr0, mapping70, cam_t, focal, image_w, image_h, torch
        )

        repro = weighted_reprojection_loss(pred2d, target, weights, image_diag, torch)
        pose_prior = (delta_model[:, 3:136] ** 2).mean()
        cam_prior = (delta_cam ** 2).mean()
        id_prior = torch.zeros((), device=device)
        if delta_identity is not None:
            id_prior = (delta_identity ** 2).mean()

        loss = (
            repro
            + args.pose_prior_weight * pose_prior
            + args.camera_prior_weight * cam_prior
            + args.identity_prior_weight * id_prior
        )
        if not torch.isfinite(loss):
            raise RuntimeError("Non-finite MHR refinement loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(parameters, max_norm=5.0)
        optimizer.step()

        value = float(loss.detach().item())
        if value < best_loss:
            best_loss = value
            best_state = {
                "delta_model": delta_model.detach().clone(),
                "delta_cam": delta_cam.detach().clone(),
                "delta_identity": delta_identity.detach().clone() if delta_identity is not None else None,
            }

        if step == 0 or (step + 1) % max(1, args.steps // 10) == 0 or step + 1 == args.steps:
            with torch.no_grad():
                rmse = float(rmse_pixels(pred2d, target, weights, torch).item())
            emit("phase", phase="refine", progress=float(step + 1) / args.steps, loss=value, rmse_px=rmse)

    if best_state is None:
        raise RuntimeError("MHR refinement produced no valid state")

    final_model = model0 + best_state["delta_model"] * model_mask
    final_cam = cam0 + best_state["delta_cam"]
    final_identity = identity0
    if best_state["delta_identity"] is not None:
        final_identity = identity0 + best_state["delta_identity"]

    with torch.no_grad():
        vertices_axes, joints_axes, skeleton_state, keypoints3d, keypoints2d = evaluate_mhr(
            mhr_model,
            final_identity,
            final_model,
            expr0,
            mapping70,
            final_cam,
            focal,
            image_w,
            image_h,
            torch,
        )
        rmse_after = float(rmse_pixels(keypoints2d, target, weights, torch).item())

    vertices_camera = vertices_axes + final_cam[:, None, :]
    joints_camera = joints_axes + final_cam[:, None, :]

    # SAM 3D Body's official MHR head constructs the 204 model parameters as
    # [full_pose_params(136), scales(68)]. For an anthropometric stature prior,
    # keep the fitted subject identity and 68 fitted scales, but neutralize
    # translation/global/body pose. MHR Y is the vertical axis before SAM's
    # camera-axis sign flip, and MHR outputs are converted from centimeters to
    # meters by /100 in the official SAM 3D Body head.
    neutral_model = torch.zeros_like(final_model)
    neutral_model[:, 136:204] = final_model[:, 136:204]
    neutral_expr = torch.zeros_like(expr0)
    with torch.no_grad():
        neutral_vertices_raw, _neutral_skeleton = mhr_model(
            final_identity,
            neutral_model,
            neutral_expr,
        )
    neutral_vertices_m = neutral_vertices_raw / 100.0
    neutral_y = neutral_vertices_m[..., 1]
    neutral_stature_m = float(
        (neutral_y.max(dim=1).values - neutral_y.min(dim=1).values)[0].item()
    )
    neutral_extent_xyz_m = (
        neutral_vertices_m.amax(dim=1) - neutral_vertices_m.amin(dim=1)
    )[0]
    if not math.isfinite(neutral_stature_m) or not (0.5 <= neutral_stature_m <= 3.0):
        raise RuntimeError(
            f"Implausible neutral MHR stature: {neutral_stature_m:.4f} m"
        )

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out_dir / "mhr_final.npz",
        vertices_mhr_camera_axes=vertices_axes[0].cpu().numpy().astype(np.float32),
        vertices_camera=vertices_camera[0].cpu().numpy().astype(np.float32),
        joint_coords_mhr_camera_axes=joints_axes[0].cpu().numpy().astype(np.float32),
        joint_coords_camera=joints_camera[0].cpu().numpy().astype(np.float32),
        skeleton_state_raw=skeleton_state[0].cpu().numpy().astype(np.float32),
        keypoints3d_mhr70=keypoints3d[0].cpu().numpy().astype(np.float32),
        keypoints2d_mhr70=keypoints2d[0].cpu().numpy().astype(np.float32),
        model_parameters=final_model[0].cpu().numpy().astype(np.float32),
        identity_coeffs=final_identity[0].cpu().numpy().astype(np.float32),
        face_expr_coeffs=expr0[0].cpu().numpy().astype(np.float32),
        camera_translation=final_cam[0].cpu().numpy().astype(np.float32),
        focal_length=focal.cpu().numpy().astype(np.float32),
        faces=np.asarray(init_npz["faces"]),
        keypoint_mapping70=np.asarray(init_npz["keypoint_mapping70"], dtype=np.float32),
        neutral_stature_m=np.asarray([neutral_stature_m], dtype=np.float32),
        neutral_extent_xyz_m=neutral_extent_xyz_m.cpu().numpy().astype(np.float32),
    )

    meta = {
        "schema": "sphysics.mhr_final.v1",
        "provider": "MHR TorchScript refinement",
        "steps": args.steps,
        "active_keypoints": active,
        "score_threshold": args.score_threshold,
        "optimize_identity": bool(args.optimize_identity),
        "rmse_before_px": rmse_before,
        "rmse_after_px": rmse_after,
        "best_loss": best_loss,
        "neutral_stature": {
            "meters": neutral_stature_m,
            "extent_xyz_m": neutral_extent_xyz_m.cpu().numpy().astype(float).tolist(),
            "method": "MHR neutral pose with fitted identity and fitted 68 scale parameters",
            "vertical_axis": "MHR +Y before SAM 3D Body camera-axis sign flip",
            "parameter_layout": "[pose/translation 0:136, scales 136:204]",
        },
        "constraints": {
            "optimized_model_parameter_range": [3, 136],
            "fixed_global_translation_parameters": [0, 3],
            "fixed_scale_parameters": [136, 204],
            "camera_translation_optimized_separately": True,
            "focal_length_fixed": True,
        },
        "coordinate_notes": {
            "vertices_mhr_camera_axes": "MHR output divided by 100 and Y/Z flipped to match SAM 3D Body camera-axis convention; camera translation not added.",
            "vertices_camera": "vertices_mhr_camera_axes plus refined camera_translation.",
            "skeleton_state_raw": "Raw MHR skeleton state. Quaternion/orientation convention is preserved for later explicit UE conversion.",
        },
    }
    (out_dir / "mhr_final.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    emit("refine_complete", rmse_before_px=rmse_before, rmse_after_px=rmse_after)
    vram_event(torch, "after_refine")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

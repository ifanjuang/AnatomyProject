from __future__ import annotations

import argparse
import json
import sys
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
    p.add_argument("--repo", required=True)
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--mhr-path", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--mask-labels", default=None)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--inference-type", choices=["full", "body"], default="full")
    p.add_argument("--bbox-margin", type=float, default=0.05)
    p.add_argument("--fov-name", default=None)
    p.add_argument("--fov-path", default=None)
    return p.parse_args()


def load_mask_and_bbox(labels_path: str | None, image_h: int, image_w: int, cv2, np, margin: float):
    if labels_path and Path(labels_path).is_file():
        labels = np.load(labels_path)
        if labels.shape[:2] != (image_h, image_w):
            labels = cv2.resize(labels.astype(np.uint8), (image_w, image_h), interpolation=cv2.INTER_NEAREST)
        mask = labels > 0
    else:
        mask = np.ones((image_h, image_w), dtype=bool)

    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        mask[:] = True
        ys, xs = np.nonzero(mask)

    x1, x2 = float(xs.min()), float(xs.max())
    y1, y2 = float(ys.min()), float(ys.max())
    mx = (x2 - x1 + 1.0) * margin
    my = (y2 - y1 + 1.0) * margin
    bbox = np.array([[
        max(0.0, x1 - mx),
        max(0.0, y1 - my),
        min(float(image_w - 1), x2 + mx),
        min(float(image_h - 1), y2 + my),
    ]], dtype=np.float32)
    return mask.astype(np.uint8)[None], bbox


def flatten_arrays(prefix, value, store, np):
    if isinstance(value, dict):
        for key, child in value.items():
            flatten_arrays(f"{prefix}.{key}" if prefix else str(key), child, store, np)
        return
    if isinstance(value, (list, tuple)):
        try:
            arr = np.asarray(value)
            if arr.dtype != object:
                store[prefix] = arr
                return
        except Exception:
            pass
        for index, child in enumerate(value):
            flatten_arrays(f"{prefix}.{index}", child, store, np)
        return
    try:
        arr = np.asarray(value)
    except Exception:
        return
    if arr.dtype == object:
        return
    store[prefix] = arr


def main() -> int:
    args = parse_args()
    repo = Path(args.repo).resolve()
    sys.path.insert(0, str(repo))

    import cv2
    import numpy as np
    import torch

    from sam_3d_body import load_sam_3d_body, SAM3DBodyEstimator

    if not torch.cuda.is_available():
        raise RuntimeError("SAM 3D Body worker requires CUDA in the current implementation")

    image = cv2.imread(str(Path(args.input)))
    if image is None:
        raise FileNotFoundError(args.input)
    image_h, image_w = image.shape[:2]
    masks, bboxes = load_mask_and_bbox(args.mask_labels, image_h, image_w, cv2, np, args.bbox_margin)

    device = torch.device(args.device)
    emit("phase", phase="load_model", progress=0.0)
    vram_event(torch, "before_load")
    model, model_cfg = load_sam_3d_body(args.checkpoint, device=device, mhr_path=args.mhr_path)

    fov_estimator = None
    if args.fov_name:
        from tools.build_fov_estimator import FOVEstimator
        fov_estimator = FOVEstimator(name=args.fov_name, device=device, path=args.fov_path or "")

    estimator = SAM3DBodyEstimator(
        sam_3d_body_model=model,
        model_cfg=model_cfg,
        human_detector=None,
        human_segmentor=None,
        fov_estimator=fov_estimator,
    )
    vram_event(torch, "after_load")
    emit("phase", phase="load_model", progress=1.0)

    emit("phase", phase="inference", progress=0.0)
    outputs = estimator.process_one_image(
        str(Path(args.input)),
        bboxes=bboxes,
        masks=masks,
        use_mask=True,
        inference_type=args.inference_type,
    )
    emit("phase", phase="inference", progress=1.0)
    if not outputs:
        raise RuntimeError("SAM 3D Body returned no person")

    out = outputs[0]
    arrays = {
        "faces": np.asarray(estimator.faces),
        "bbox": np.asarray(out["bbox"]),
        "focal_length": np.asarray(out["focal_length"]),
    }

    # The first 70 rows match the official MHR70 keypoint block. Saving only
    # these rows is enough for the structural refiner and is much smaller than
    # serializing the full 308 x (vertices+joints) matrix.
    if hasattr(model, "head_pose") and hasattr(model.head_pose, "keypoint_mapping"):
        arrays["keypoint_mapping70"] = (
            model.head_pose.keypoint_mapping[:70].detach().float().cpu().numpy()
        )

    for key in [
        "pred_keypoints_3d",
        "pred_keypoints_2d",
        "pred_vertices",
        "pred_cam_t",
        "pred_pose_raw",
        "global_rot",
        "body_pose_params",
        "hand_pose_params",
        "scale_params",
        "shape_params",
        "expr_params",
        "pred_joint_coords",
        "pred_global_rots",
        "mhr_model_params",
    ]:
        if key in out:
            flatten_arrays(key, out[key], arrays, np)

    required = ["shape_params", "expr_params", "mhr_model_params", "pred_cam_t", "keypoint_mapping70"]
    missing = [key for key in required if key not in arrays]
    if missing:
        raise RuntimeError(f"SAM 3D Body output is missing MHR refinement fields: {missing}")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output_dir / "mhr_init.npz", **arrays)

    meta = {
        "schema": "sphysics.mhr_init.v2",
        "source_size_hw": [int(image_h), int(image_w)],
        "bbox_xyxy": bboxes[0].astype(float).tolist(),
        "inference_type": args.inference_type,
        "fields": {key: list(value.shape) for key, value in arrays.items()},
        "provider": "SAM 3D Body",
        "representation": "MHR initialization",
        "rotations_advisory": True,
        "note": "Final joint transforms must be recomputed from refined MHR parameters; do not treat pred_global_rots as authoritative after refinement.",
    }
    (output_dir / "mhr_init.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    vram_event(torch, "after_inference")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

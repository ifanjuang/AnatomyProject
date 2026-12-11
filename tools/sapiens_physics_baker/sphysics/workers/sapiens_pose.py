from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="

MHR70_NAMES = [
    "nose","left_eye","right_eye","left_ear","right_ear",
    "left_shoulder","right_shoulder","left_elbow","right_elbow",
    "left_hip","right_hip","left_knee","right_knee","left_ankle","right_ankle",
    "left_big_toe_tip","left_small_toe_tip","left_heel",
    "right_big_toe_tip","right_small_toe_tip","right_heel",
    "right_thumb_tip","right_thumb_first_joint","right_thumb_second_joint","right_thumb_third_joint",
    "right_index_tip","right_index_first_joint","right_index_second_joint","right_index_third_joint",
    "right_middle_tip","right_middle_first_joint","right_middle_second_joint","right_middle_third_joint",
    "right_ring_tip","right_ring_first_joint","right_ring_second_joint","right_ring_third_joint",
    "right_pinky_tip","right_pinky_first_joint","right_pinky_second_joint","right_pinky_third_joint",
    "right_wrist",
    "left_thumb_tip","left_thumb_first_joint","left_thumb_second_joint","left_thumb_third_joint",
    "left_index_tip","left_index_first_joint","left_index_second_joint","left_index_third_joint",
    "left_middle_tip","left_middle_first_joint","left_middle_second_joint","left_middle_third_joint",
    "left_ring_tip","left_ring_first_joint","left_ring_second_joint","left_ring_third_joint",
    "left_pinky_tip","left_pinky_first_joint","left_pinky_second_joint","left_pinky_third_joint",
    "left_wrist",
    "left_olecranon","right_olecranon","left_cubital_fossa","right_cubital_fossa",
    "left_acromion","right_acromion","neck",
]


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
    p.add_argument("--config", required=True)
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--sapiens-repo", default=None)
    p.add_argument("--mask-labels", default=None)
    p.add_argument("--bbox-margin", type=float, default=0.05)
    return p.parse_args()


def bbox_from_labels(labels_path: str | None, image_h: int, image_w: int, cv2, np, margin: float):
    if not labels_path:
        return np.array([0, 0, image_w - 1, image_h - 1], dtype=np.float32)
    path = Path(labels_path)
    if not path.is_file():
        emit("log", message=f"Segmentation labels unavailable, using full image bbox: {path}")
        return np.array([0, 0, image_w - 1, image_h - 1], dtype=np.float32)

    labels = np.load(path)
    if labels.shape[:2] != (image_h, image_w):
        labels = cv2.resize(labels.astype(np.uint8), (image_w, image_h), interpolation=cv2.INTER_NEAREST)
    mask = labels > 0
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return np.array([0, 0, image_w - 1, image_h - 1], dtype=np.float32)

    x1, x2 = float(xs.min()), float(xs.max())
    y1, y2 = float(ys.min()), float(ys.max())
    mx = (x2 - x1 + 1.0) * margin
    my = (y2 - y1 + 1.0) * margin
    return np.array([
        max(0.0, x1 - mx),
        max(0.0, y1 - my),
        min(float(image_w - 1), x2 + mx),
        min(float(image_h - 1), y2 + my),
    ], dtype=np.float32)


def main() -> int:
    args = parse_args()
    repo = Path(args.sapiens_repo).resolve() if args.sapiens_repo else None
    if repo is not None:
        sys.path.insert(0, str(repo))

    import cv2
    import numpy as np
    import torch

    from sapiens.pose.datasets import parse_pose_metainfo, UDPHeatmap
    from sapiens.pose.models import init_model

    image = cv2.imread(str(Path(args.input)))
    if image is None:
        raise FileNotFoundError(args.input)
    image_h, image_w = image.shape[:2]
    bbox = bbox_from_labels(args.mask_labels, image_h, image_w, cv2, np, args.bbox_margin)

    emit("phase", phase="load_model", progress=0.0)
    vram_event(torch, "before_load")
    model = init_model(args.config, args.checkpoint, device=args.device)
    model.eval()
    vram_event(torch, "after_load")
    emit("phase", phase="load_model", progress=1.0)

    metainfo_path = (
        repo / "sapiens/pose/configs/_base_/keypoints308.py"
        if repo is not None
        else Path("configs/_base_/keypoints308.py")
    )
    model.pose_metainfo = parse_pose_metainfo(dict(from_file=str(metainfo_path)))
    codec_cfg = model.cfg.codec.copy()
    codec_type = codec_cfg.pop("type")
    if codec_type != "UDPHeatmap":
        raise RuntimeError(f"Unsupported Sapiens pose codec: {codec_type}")
    model.codec = UDPHeatmap(**codec_cfg)

    data_info = {
        "img": image,
        "bbox": bbox[None],
        "bbox_score": np.ones(1, dtype=np.float32),
    }
    data = model.pipeline(data_info)
    data = model.data_preprocessor(data)
    inputs = data["inputs"]
    data_samples = data["data_samples"]

    emit("phase", phase="inference", progress=0.0)
    with torch.inference_mode():
        pred = model(inputs)
        if model.cfg.val_cfg is not None and model.cfg.val_cfg.get("flip_test", False):
            pred_flipped = model(inputs.flip(-1)).flip(-1)
            flip_indices = model.pose_metainfo["flip_indices"]
            pred_flipped = pred_flipped[:, flip_indices]
            pred = (pred + pred_flipped) / 2.0
    emit("phase", phase="inference", progress=1.0)

    pred_np = pred.cpu().numpy()
    keypoints, scores = model.codec.decode(pred_np[0])
    keypoints = keypoints[0]
    scores = scores[0]

    input_size = np.asarray(data_samples["meta"]["input_size"]).reshape(-1, 2)[0]
    bbox_center = np.asarray(data_samples["meta"]["bbox_center"]).reshape(-1, 2)[0]
    bbox_scale = np.asarray(data_samples["meta"]["bbox_scale"]).reshape(-1, 2)[0]
    keypoints = keypoints / input_size * bbox_scale + bbox_center - 0.5 * bbox_scale

    if keypoints.shape[0] != 308:
        raise RuntimeError(f"Expected 308 keypoints, got {keypoints.shape[0]}")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    payload308 = {
        "schema": "sphysics.pose308.v1",
        "source_size_hw": [int(image_h), int(image_w)],
        "bbox_xyxy": bbox.astype(float).tolist(),
        "coordinate_space": "source_image_pixels",
        "num_keypoints": 308,
        "keypoints_xy": keypoints.astype(float).tolist(),
        "scores": scores.astype(float).reshape(-1).tolist(),
    }
    (out_dir / "pose308.json").write_text(json.dumps(payload308, indent=2), encoding="utf-8")

    payload70 = {
        "schema": "sphysics.mhr70_prompt.v1",
        "source_size_hw": [int(image_h), int(image_w)],
        "coordinate_space": "source_image_pixels",
        "source": "Sapiens2 Goliath-308 first 70 keypoints",
        "names": MHR70_NAMES,
        "keypoints_xy": keypoints[:70].astype(float).tolist(),
        "scores": scores[:70].astype(float).reshape(-1).tolist(),
    }
    (out_dir / "pose_mhr70.json").write_text(json.dumps(payload70, indent=2), encoding="utf-8")
    vram_event(torch, "after_inference")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

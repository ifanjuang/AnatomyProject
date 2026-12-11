from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path


EVENT_PREFIX = "SPHYSICS_EVENT="


def emit(event: str, **payload) -> None:
    data = {"event": event, "time": time.time(), **payload}
    print(EVENT_PREFIX + json.dumps(data, separators=(",", ":")), flush=True)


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
    p.add_argument("--task", required=True, choices=["segmentation", "matting", "pointmap", "normal"])
    p.add_argument("--config", required=True)
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--sapiens-repo", default=None)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.sapiens_repo:
        sys.path.insert(0, str(Path(args.sapiens_repo).resolve()))

    import cv2
    import numpy as np
    import torch
    import torch.nn.functional as F

    from sapiens.dense.models import init_model

    image_path = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(f"Could not read image: {image_path}")
    source_h, source_w = image.shape[:2]

    emit("phase", phase="load_model", progress=0.0)
    vram_event(torch, "before_load")
    model = init_model(args.config, args.checkpoint, device=args.device)
    model.eval()
    vram_event(torch, "after_load")
    emit("phase", phase="load_model", progress=1.0)

    data = model.pipeline(dict(img=image))
    data = model.data_preprocessor(data)
    inputs = data["inputs"]
    data_samples = data.get("data_samples")

    emit("phase", phase="inference", progress=0.0)
    with torch.inference_mode():
        if args.task == "segmentation":
            _segmentation(model, inputs, source_h, source_w, output_dir, np, torch, F)
        elif args.task == "matting":
            _matting(model, inputs, data_samples, source_h, source_w, output_dir, np, torch)
        elif args.task == "pointmap":
            _pointmap(model, inputs, data_samples, source_h, source_w, output_dir, np, torch)
        elif args.task == "normal":
            _normal(model, inputs, data_samples, source_h, source_w, output_dir, np, torch)
        else:
            raise AssertionError(args.task)
    emit("phase", phase="inference", progress=1.0)
    vram_event(torch, "after_inference")

    # The process exits immediately after serialization. We intentionally do not
    # rely on torch.cuda.empty_cache() as the primary VRAM cleanup mechanism.
    return 0


def _padding(data_samples):
    if not data_samples:
        return 0, 0, 0, 0
    try:
        p = data_samples["meta"].get("padding_size", (0, 0, 0, 0))
        return tuple(int(v) for v in p)
    except Exception:
        return 0, 0, 0, 0


def _crop_unpad(tensor, inputs, data_samples):
    left, right, top, bottom = _padding(data_samples)
    h, w = inputs.shape[-2:]
    y1 = top
    y2 = h - bottom if bottom else h
    x1 = left
    x2 = w - right if right else w
    return tensor[..., y1:y2, x1:x2], {
        "network_size_hw": [int(h), int(w)],
        "padding_lrtb": [left, right, top, bottom],
        "content_size_hw": [int(y2 - y1), int(x2 - x1)],
    }


def _write_meta(path: Path, *, source_h: int, source_w: int, task: str, raster_h: int, raster_w: int, transform: dict, extra: dict | None = None):
    meta = {
        "schema": "sphysics.raster.v1",
        "task": task,
        "source_size_hw": [source_h, source_w],
        "raster_size_hw": [raster_h, raster_w],
        "raster_to_source_uv": {
            "type": "linear_full_frame",
            "u": "x/(W-1)",
            "v": "y/(H-1)",
        },
        "preprocess": transform,
        "storage_note": "Raster is kept at native/unpadded inference resolution; sample via source-normalized UV when fusing tasks.",
    }
    if extra:
        meta.update(extra)
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _segmentation(model, inputs, source_h, source_w, out, np, torch, F):
    logits = model(inputs)
    # Segmentation uses a direct resize pipeline in the official model. Keep the
    # native network raster instead of inflating probabilities to source 4K.
    probabilities = torch.softmax(logits.float(), dim=1)
    labels = probabilities.argmax(dim=1)[0]
    entropy = -(probabilities.clamp_min(1e-8) * probabilities.clamp_min(1e-8).log()).sum(dim=1)[0]
    entropy = entropy / math.log(probabilities.shape[1])

    probs_np = probabilities[0].to(dtype=torch.float16).cpu().numpy()
    labels_np = labels.to(dtype=torch.uint8).cpu().numpy()
    entropy_np = entropy.to(dtype=torch.float16).cpu().numpy()
    np.savez_compressed(out / "segmentation.npz", probabilities=probs_np, entropy=entropy_np)
    np.save(out / "segmentation_labels.npy", labels_np)
    h, w = labels_np.shape
    _write_meta(
        out / "segmentation_meta.json",
        source_h=source_h,
        source_w=source_w,
        task="segmentation",
        raster_h=h,
        raster_w=w,
        transform={"network_size_hw": [int(inputs.shape[-2]), int(inputs.shape[-1])], "padding_lrtb": [0, 0, 0, 0], "content_size_hw": [h, w]},
        extra={"classes": int(probabilities.shape[1]), "probability_dtype": "float16", "entropy_normalized_0_1": True},
    )


def _matting(model, inputs, data_samples, source_h, source_w, out, np, torch):
    outputs = model(inputs)
    outputs, transform = _crop_unpad(outputs, inputs, data_samples)
    raw = outputs[0].float().cpu().numpy()
    fgr = raw[0:3].clip(0, 1).astype(np.float16)
    alpha = raw[3].clip(0, 1).astype(np.float16)
    np.savez_compressed(out / "matting.npz", foreground_premult_rgb=fgr, alpha=alpha)
    h, w = alpha.shape
    _write_meta(out / "matting_meta.json", source_h=source_h, source_w=source_w, task="matting", raster_h=h, raster_w=w, transform=transform)


def _pointmap(model, inputs, data_samples, source_h, source_w, out, np, torch):
    pointmap, scale = model(inputs)
    pointmap = pointmap / scale
    pointmap, transform = _crop_unpad(pointmap, inputs, data_samples)
    xyz = pointmap[0].float().cpu().numpy().transpose(1, 2, 0).astype(np.float32)
    depth = xyz[..., 2].astype(np.float32)
    scale_np = scale.detach().float().cpu().numpy().reshape(-1).astype(np.float32)
    np.savez_compressed(out / "pointmap.npz", xyz=xyz, depth=depth, predicted_scale=scale_np)
    h, w = depth.shape
    _write_meta(
        out / "pointmap_meta.json",
        source_h=source_h,
        source_w=source_w,
        task="pointmap",
        raster_h=h,
        raster_w=w,
        transform=transform,
        extra={"xyz_dtype": "float32", "coordinate_space": "Sapiens camera-space output after pointmap/scale"},
    )


def _normal(model, inputs, data_samples, source_h, source_w, out, np, torch):
    normal = model(inputs)
    normal = normal / torch.norm(normal, dim=1, keepdim=True).clamp(min=1e-8)
    normal, transform = _crop_unpad(normal, inputs, data_samples)
    normals = normal[0].to(dtype=torch.float16).cpu().numpy().transpose(1, 2, 0)
    np.savez_compressed(out / "normal.npz", xyz=normals)
    h, w = normals.shape[:2]
    _write_meta(
        out / "normal_meta.json",
        source_h=source_h,
        source_w=source_w,
        task="normal",
        raster_h=h,
        raster_w=w,
        transform=transform,
        extra={"normal_dtype": "float16", "coordinate_space": "camera", "unit_length_before_fp16_quantization": True},
    )


if __name__ == "__main__":
    raise SystemExit(main())

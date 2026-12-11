from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

try:
    from .sapiens_dense import (
        _matting,
        _normal,
        _pointmap,
        _segmentation,
        emit,
        vram_event,
    )
except ImportError:
    from sapiens_dense import (
        _matting,
        _normal,
        _pointmap,
        _segmentation,
        emit,
        vram_event,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--task", required=True, choices=["segmentation", "matting", "pointmap", "normal"])
    p.add_argument("--config", required=True)
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--batch-json", required=True)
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

    batch_path = Path(args.batch_json)
    payload = json.loads(batch_path.read_text(encoding="utf-8"))
    items = list(payload.get("items") or [])
    if not items:
        raise ValueError("Batch manifest contains no items")

    emit("phase", phase="load_model", progress=0.0, batch_items=len(items))
    vram_event(torch, "before_load")
    model = init_model(args.config, args.checkpoint, device=args.device)
    model.eval()
    vram_event(torch, "after_load")
    emit("phase", phase="load_model", progress=1.0, batch_items=len(items))

    for index, item in enumerate(items):
        image_path = Path(item["input"])
        output_dir = Path(item["output_dir"])
        output_dir.mkdir(parents=True, exist_ok=True)

        emit(
            "batch_item_start",
            item_id=str(item.get("id", index)),
            index=index,
            total=len(items),
            input=str(image_path),
        )

        image = cv2.imread(str(image_path))
        if image is None:
            raise FileNotFoundError(f"Could not read image: {image_path}")
        source_h, source_w = image.shape[:2]

        data = model.pipeline(dict(img=image))
        data = model.data_preprocessor(data)
        inputs = data["inputs"]
        data_samples = data.get("data_samples")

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

        emit(
            "batch_item_complete",
            item_id=str(item.get("id", index)),
            index=index,
            total=len(items),
            progress=float(index + 1) / float(len(items)),
        )

    vram_event(torch, "after_batch")
    emit("batch_complete", task=args.task, items=len(items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

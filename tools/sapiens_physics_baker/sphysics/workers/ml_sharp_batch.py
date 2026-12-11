from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="


def emit(event: str, **payload) -> None:
    print(
        EVENT_PREFIX
        + json.dumps({"event": event, "time": time.time(), **payload}, separators=(",", ":")),
        flush=True,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--batch-json", required=True)
    p.add_argument("--checkpoint")
    p.add_argument("--device", default="cuda:0")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    import torch

    from sharp.cli.predict import DEFAULT_MODEL_URL, predict_image
    from sharp.models import PredictorParams, create_predictor
    from sharp.utils import io
    from sharp.utils.gaussians import save_ply

    payload = json.loads(Path(args.batch_json).read_text(encoding="utf-8"))
    items = list(payload.get("items") or [])
    if not items:
        raise ValueError("ml-sharp batch contains no items")

    device_name = args.device
    if device_name == "default":
        if torch.cuda.is_available():
            device_name = "cuda"
        elif torch.mps.is_available():
            device_name = "mps"
        else:
            device_name = "cpu"
    device = torch.device(device_name)

    emit("phase", phase="ml_sharp_load", progress=0.0, items=len(items))
    if args.checkpoint:
        state_dict = torch.load(args.checkpoint, weights_only=True, map_location="cpu")
        checkpoint_desc = str(Path(args.checkpoint).resolve())
    else:
        state_dict = torch.hub.load_state_dict_from_url(DEFAULT_MODEL_URL, progress=True)
        checkpoint_desc = DEFAULT_MODEL_URL

    predictor = create_predictor(PredictorParams())
    predictor.load_state_dict(state_dict)
    predictor.eval()
    predictor.to(device)
    emit("phase", phase="ml_sharp_load", progress=1.0, items=len(items))

    for index, item in enumerate(items):
        source = Path(item["input"]).resolve()
        out = Path(item["output_dir"]).resolve()
        out.mkdir(parents=True, exist_ok=True)

        emit(
            "batch_item_start",
            task="geometry.ml_sharp",
            item_id=item["id"],
            index=index,
            total=len(items),
            input=str(source),
        )

        image, _color_space, f_px = io.load_rgb(source)
        source_h, source_w = image.shape[:2]
        with torch.inference_mode():
            gaussians = predict_image(predictor, image, f_px, device)

        ply_path = out / "gaussians.ply"
        save_ply(gaussians, float(f_px), (source_h, source_w), ply_path)
        count = int(gaussians.mean_vectors.shape[-2])

        meta = {
            "schema": "humanasset.ml_sharp.v1",
            "provider": "apple-aiml-research/ml-sharp",
            "representation": "3d_gaussian_splats",
            "native_asset": str(ply_path),
            "gaussian_count": count,
            "metric": True,
            "absolute_scale": True,
            "camera_convention": "OpenCV: x right, y down, z forward",
            "source_size_hw": [int(source_h), int(source_w)],
            "focallength_px": float(f_px),
            "export_color_space": "sRGB",
            "internal_prediction_color_space": "linearRGB",
            "native_render_preferred": True,
            "checkpoint": checkpoint_desc,
            "batch_model_resident": True,
        }
        (out / "geometry_meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        emit(
            "batch_item_complete",
            task="geometry.ml_sharp",
            item_id=item["id"],
            index=index,
            total=len(items),
            progress=float(index + 1) / float(len(items)),
        )

    emit("batch_complete", task="geometry.ml_sharp", items=len(items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

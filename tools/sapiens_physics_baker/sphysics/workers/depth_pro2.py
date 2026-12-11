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
    p.add_argument("--input", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--model", default="depthpro2-h")
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--precision", choices=["auto", "bf16", "fp16", "fp32"], default="auto")
    p.add_argument("--focal-length-px", type=float, default=None)
    return p.parse_args()


def main() -> int:
    args = parse_args()

    import numpy as np
    import torch

    from depth_pro_2 import create_model_and_transforms, load_rgb

    source = Path(args.input).resolve()
    out = Path(args.output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    device_name = args.device
    if device_name == "default":
        if torch.cuda.is_available():
            device_name = "cuda"
        elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            device_name = "mps"
        else:
            device_name = "cpu"
    device = torch.device(device_name)

    if args.precision == "auto":
        precision = None
    else:
        precision = {
            "bf16": torch.bfloat16,
            "fp16": torch.float16,
            "fp32": torch.float32,
        }[args.precision]

    image, exif_focal_px = load_rgb(source)
    source_h, source_w = image.shape[:2]
    focal_input = args.focal_length_px if args.focal_length_px is not None else exif_focal_px

    emit(
        "phase",
        phase="depthpro2_load",
        progress=0.0,
        model=args.model,
        device=str(device),
        source_size_hw=[int(source_h), int(source_w)],
    )

    # Current official API: create_model_and_transforms(model, device, precision).
    model, transform = create_model_and_transforms(args.model, device, precision)
    model.eval()

    emit("phase", phase="depthpro2_load", progress=1.0, model=args.model)
    emit("phase", phase="depthpro2_inference", progress=0.0)

    with torch.inference_mode():
        prediction = model.infer(transform(image), f_px=focal_input)

    depth = prediction["depth"].float().detach().cpu().numpy().astype(np.float32)
    focal_px = float(prediction["focallength_px"].detach().float().cpu().item())

    if depth.shape != (source_h, source_w):
        raise RuntimeError(
            f"Depth Pro 2 returned {depth.shape}, expected source resolution {(source_h, source_w)}"
        )

    np.savez(
        out / "depth_pro2.npz",
        depth=depth,
        focallength_px=np.float32(focal_px),
    )

    focal_source = (
        "user"
        if args.focal_length_px is not None
        else ("exif" if exif_focal_px is not None else "estimated")
    )
    finite = np.isfinite(depth) & (depth > 0)
    meta = {
        "schema": "humanasset.depth_pro2.v1",
        "provider": "apple-aiml-research/ml-depth-pro-2",
        "model": args.model,
        "source_size_hw": [int(source_h), int(source_w)],
        "depth_units": "meter",
        "depth_definition": "camera_z",
        "metric": True,
        "camera_convention": "OpenCV: x right, y down, z forward",
        "principal_point_assumption": "source image center unless externally calibrated",
        "focallength_px": focal_px,
        "focal_source": focal_source,
        "precision": args.precision,
        "finite_positive_fraction": float(finite.mean()),
        "native_resolution": True,
        "note": (
            "Depth Pro 2 recommends keeping the input at full resolution for sharp edges and "
            "metric stability. No baker-side resize is applied."
        ),
    }
    (out / "depth_pro2_meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    emit(
        "phase",
        phase="depthpro2_inference",
        progress=1.0,
        focal_length_px=focal_px,
        focal_source=focal_source,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

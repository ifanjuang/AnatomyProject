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
    p.add_argument("--frame-manifest", required=True)
    p.add_argument("--output-map", required=True)
    p.add_argument("--model", default="depthpro2-h")
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--precision", choices=["auto", "bf16", "fp16", "fp32"], default="auto")
    p.add_argument("--mode", choices=["buffered", "unbuffered"], default="buffered")
    p.add_argument("--window", type=int, default=16)
    p.add_argument("--overlap", type=int, default=4)
    p.add_argument("--focal-length-px", type=float, default=None)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.window < 1:
        raise ValueError("--window must be >= 1")
    if args.mode == "buffered" and not (0 <= args.overlap < args.window):
        raise ValueError("--overlap must satisfy 0 <= overlap < window in buffered mode")

    import numpy as np
    import torch

    from depth_pro_2 import create_model_and_transforms, load_rgb

    frame_manifest = json.loads(
        Path(args.frame_manifest).read_text(encoding="utf-8")
    )
    output_map = json.loads(
        Path(args.output_map).read_text(encoding="utf-8")
    )
    frames = list(frame_manifest.get("frames") or [])
    outputs = list(output_map.get("items") or [])
    if not frames:
        raise ValueError("Frame manifest is empty")
    if len(frames) != len(outputs):
        raise ValueError(
            f"Frame/output count mismatch: {len(frames)} vs {len(outputs)}"
        )

    device_name = args.device
    if device_name == "default":
        if torch.cuda.is_available():
            device_name = "cuda"
        elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            device_name = "mps"
        else:
            device_name = "cpu"
    device = torch.device(device_name)
    precision = None if args.precision == "auto" else {
        "bf16": torch.bfloat16,
        "fp16": torch.float16,
        "fp32": torch.float32,
    }[args.precision]

    emit(
        "phase",
        phase="depthpro2_video_load",
        progress=0.0,
        model=args.model,
        frames=len(frames),
        window=args.window,
        overlap=args.overlap,
        mode=args.mode,
    )
    model, transform = create_model_and_transforms(args.model, device, precision)
    model.eval()
    emit("phase", phase="depthpro2_video_load", progress=1.0)

    def transformed_frames():
        expected_size = None
        for frame in frames:
            image, _ = load_rgb(frame["path"])
            size = tuple(image.shape[:2])
            if expected_size is None:
                expected_size = size
            elif size != expected_size:
                raise RuntimeError(
                    f"Depth Pro 2 video requires one frame size; got {size}, expected {expected_size}"
                )
            yield transform(image)

    predictions = model.infer_video(
        transformed_frames(),
        window=int(args.window),
        overlap=int(args.overlap),
        f_px=args.focal_length_px,
        mode=args.mode,
    )

    count = 0
    shared_focal = None
    for prediction, frame, target in zip(predictions, frames, outputs, strict=True):
        depth = prediction["depth"]
        if depth is None:
            raise RuntimeError("Depth Pro 2 video prediction has no metric depth")
        depth_np = depth.float().detach().cpu().numpy().astype(np.float32)
        focal_px = float(
            prediction["focallength_px"].detach().float().cpu().item()
        )
        if shared_focal is None:
            shared_focal = focal_px
        elif abs(focal_px - shared_focal) > max(1e-3, 1e-6 * shared_focal):
            raise RuntimeError(
                f"Depth Pro 2 video focal changed across frames: {shared_focal} -> {focal_px}"
            )

        out = Path(target["output_dir"]).resolve()
        out.mkdir(parents=True, exist_ok=True)
        np.savez(
            out / "depth_pro2.npz",
            depth=depth_np,
            focallength_px=np.float32(focal_px),
        )

        finite = np.isfinite(depth_np) & (depth_np > 0)
        meta = {
            "schema": "humanasset.depth_pro2.v1",
            "provider": "apple-aiml-research/ml-depth-pro-2",
            "model": args.model,
            "source_size_hw": list(depth_np.shape),
            "depth_units": "meter",
            "depth_definition": "camera_z",
            "metric": True,
            "camera_convention": "OpenCV: x right, y down, z forward",
            "principal_point_assumption": "source image center unless externally calibrated",
            "focallength_px": focal_px,
            "focal_source": (
                "user"
                if args.focal_length_px is not None
                else f"video_first_window_{min(args.window, len(frames))}_estimate"
            ),
            "precision": args.precision,
            "finite_positive_fraction": float(finite.mean()),
            "native_resolution": True,
            "video_temporal": True,
            "video_mode": args.mode,
            "video_window": int(args.window),
            "video_overlap": int(args.overlap),
            "video_frame_index": int(frame["index"]),
            "video_shared_focal": True,
        }
        (out / "depth_pro2_meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        count += 1
        emit(
            "batch_item_complete",
            task="geometry.depth_pro2.video",
            item_id=target["id"],
            index=count - 1,
            total=len(frames),
            progress=float(count) / float(len(frames)),
        )

    if count != len(frames):
        raise RuntimeError(
            f"Depth Pro 2 video yielded {count} predictions for {len(frames)} frames"
        )

    summary = {
        "schema": "humanasset.depth_pro2_video.v1",
        "frames": count,
        "focallength_px": shared_focal,
        "mode": args.mode,
        "window": int(args.window),
        "overlap": int(args.overlap),
        "metric": True,
        "shared_focal": True,
        "created_unix": time.time(),
    }
    summary_path = Path(args.output_map).with_name("depth_pro2_video_manifest.json")
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    emit(
        "depthpro2_video_complete",
        frames=count,
        focal_length_px=shared_focal,
        mode=args.mode,
        window=args.window,
        overlap=args.overlap,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import hashlib
import json
import time
from fractions import Fraction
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
    p.add_argument("--png-compress-level", type=int, default=1)
    return p.parse_args()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(8 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def rational_text(value) -> str | None:
    if value is None:
        return None
    try:
        f = Fraction(value)
        return f"{f.numerator}/{f.denominator}"
    except Exception:
        return str(value)


def main() -> int:
    args = parse_args()

    import av
    import numpy as np
    from PIL import Image

    source = Path(args.input).resolve()
    root = Path(args.output_dir).resolve()
    frames_dir = root / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    source_sha = sha256_file(source)
    emit("video_extract_start", source=str(source), sha256=source_sha)

    frames = []
    fps = 30.0
    average_rate = None
    time_base = None
    rotation = 0

    with av.open(str(source)) as container:
        if not container.streams.video:
            raise RuntimeError(f"No video stream in {source}")
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"

        fps = float(stream.average_rate or 30.0)
        average_rate = rational_text(stream.average_rate)
        time_base = rational_text(stream.time_base)

        for index, frame in enumerate(container.decode(stream)):
            image = frame.to_ndarray(format="rgb24")
            frame_rotation = int(getattr(frame, "rotation", 0) or 0)
            rotation = frame_rotation
            if frame_rotation:
                image = np.ascontiguousarray(
                    np.rot90(image, frame_rotation // 90)
                )

            if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
                raise RuntimeError(
                    f"Unexpected decoded frame format at {index}: {image.dtype} {image.shape}"
                )

            frame_path = frames_dir / f"{index:06d}.png"
            Image.fromarray(image, mode="RGB").save(
                frame_path,
                compress_level=max(0, min(9, int(args.png_compress_level))),
            )

            pts = frame.pts
            seconds = None
            if pts is not None and frame.time_base is not None:
                seconds = float(pts * frame.time_base)

            frames.append({
                "index": index,
                "path": str(frame_path),
                "sha256": sha256_file(frame_path),
                "source_pts": int(pts) if pts is not None else None,
                "source_time_seconds": seconds,
                "size_hw": [int(image.shape[0]), int(image.shape[1])],
            })

    if not frames:
        raise RuntimeError(f"No frames decoded from {source}")

    first_size = frames[0]["size_hw"]
    variable_size = any(f["size_hw"] != first_size for f in frames)

    manifest = {
        "schema": "humanasset.video_frames.v1",
        "source": {
            "path": str(source),
            "sha256": source_sha,
            "suffix": source.suffix.lower(),
        },
        "frame_count": len(frames),
        "fps": fps,
        "average_rate": average_rate,
        "time_base": time_base,
        "rotation_applied_degrees": rotation,
        "upright": True,
        "variable_frame_size": variable_size,
        "frame_size_hw": first_size if not variable_size else None,
        "frame_encoding": "PNG RGB8",
        "application_crop": False,
        "frames": frames,
        "created_unix": time.time(),
    }

    manifest_path = root / "video_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    emit(
        "video_extract_complete",
        frames=len(frames),
        fps=fps,
        size_hw=first_size,
        variable_frame_size=variable_size,
        manifest=str(manifest_path),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="
SUPPORTED_OFFICIAL = {".jpg", ".jpeg", ".png", ".webp"}


def emit(event: str, **payload) -> None:
    print(
        EVENT_PREFIX
        + json.dumps({"event": event, "time": time.time(), **payload}, separators=(",", ":")),
        flush=True,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--modality", required=True, choices=["depth", "normals", "albedo"])
    p.add_argument("--batch-json", required=True)
    p.add_argument("--max-side", type=int, default=1024)
    p.add_argument("--seed", type=int, default=2025)
    p.add_argument("--checkpoint")
    return p.parse_args()


def round16(value: float) -> int:
    return max(16, int(round(value / 16.0)) * 16)


def target_resolution(width: int, height: int, max_side: int):
    if max_side <= 0:
        return None
    scale = min(1.0, float(max_side) / max(width, height))
    return round16(width * scale), round16(height * scale)


def safe_id(value: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in value)


def stage_image(source: Path, target: Path, cv2) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.suffix.lower() in SUPPORTED_OFFICIAL and target.suffix.lower() == source.suffix.lower():
        if target.exists():
            return
        try:
            os.link(source, target)
        except OSError:
            shutil.copy2(source, target)
        return

    image = cv2.imread(str(source), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"Could not read image for Marigold staging: {source}")
    if not cv2.imwrite(str(target), image):
        raise RuntimeError(f"Could not write Marigold staged PNG: {target}")


def normalize_prediction(modality: str, prediction_path: Path, out: Path, np):
    arr = np.load(prediction_path)

    if modality == "depth":
        arr = np.asarray(arr, dtype=np.float32).squeeze()
        if arr.ndim != 2:
            raise RuntimeError(f"Unexpected Marigold depth shape: {arr.shape}")
        stable_name = "depth.npy"
        np.save(out / stable_name, arr.astype(np.float32))
        convention = {
            "quantity": "affine-invariant log depth",
            "metric": False,
            "scale_shift_unknown": True,
            "use": "optional relative high-frequency geometry refinement only after alignment",
        }
    elif modality == "normals":
        arr = np.asarray(arr, dtype=np.float32)
        if arr.ndim == 3 and arr.shape[0] == 3:
            chw = arr
        elif arr.ndim == 3 and arr.shape[-1] == 3:
            chw = np.moveaxis(arr, -1, 0)
        else:
            raise RuntimeError(f"Unexpected Marigold normal shape: {arr.shape}")
        mag = np.linalg.norm(chw, axis=0, keepdims=True)
        chw = chw / np.clip(mag, 1e-8, None)
        stable_name = "normal.npy"
        np.save(out / stable_name, chw.astype(np.float32))
        convention = {
            "quantity": "surface normal",
            "coordinate_space": "camera",
            "unit_length": True,
            "use": "optional detail/confidence expert; never replaces macro physics normal directly",
        }
    else:
        arr = np.asarray(arr, dtype=np.float32)
        if arr.ndim == 3 and arr.shape[0] == 3:
            chw = arr
        elif arr.ndim == 3 and arr.shape[-1] == 3:
            chw = np.moveaxis(arr, -1, 0)
        else:
            raise RuntimeError(f"Unexpected Marigold albedo shape: {arr.shape}")
        chw = np.clip(chw, 0.0, 1.0)
        stable_name = "albedo.npy"
        np.save(out / stable_name, chw.astype(np.float32))
        convention = {
            "quantity": "albedo/base-color estimate",
            "training_target_color_space": "linear RGB [0,1]",
            "output_color_space": "sRGB",
            "note": (
                "The released albedo task is defined in linear RGB, while official "
                "scripts/infer.py explicitly requests sRGB output."
            ),
            "ue_texture_srgb": True,
        }

    return stable_name, convention, list(np.load(out / stable_name, mmap_mode="r").shape)


def main() -> int:
    args = parse_args()

    import cv2
    import numpy as np

    repo = Path(args.repo).resolve()
    infer_script = repo / "scripts" / "infer.py"
    if not infer_script.is_file():
        raise FileNotFoundError(f"Marigold V2 scripts/infer.py not found: {infer_script}")

    payload = json.loads(Path(args.batch_json).read_text(encoding="utf-8"))
    items = list(payload.get("items") or [])
    if not items:
        raise ValueError("Marigold batch contains no items")

    groups = defaultdict(list)
    for item in items:
        source = Path(item["input"]).resolve()
        image = cv2.imread(str(source), cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(f"Could not read image: {source}")
        h, w = image.shape[:2]
        target = target_resolution(w, h, int(args.max_side))
        groups[target].append((item, source, h, w))

    batch_root = Path(args.batch_json).resolve().parent
    complete = 0

    for group_index, (target, members) in enumerate(groups.items()):
        group_root = batch_root / f"_marigold_{args.modality}_{group_index:03d}"
        input_dir = group_root / "input"
        run_dir = group_root / "run"
        if group_root.exists():
            shutil.rmtree(group_root)
        input_dir.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)

        staged_map = {}
        for item, source, h, w in members:
            suffix = source.suffix.lower()
            if suffix not in SUPPORTED_OFFICIAL:
                suffix = ".png"
            staged = input_dir / f"{safe_id(str(item['id']))}{suffix}"
            stage_image(source, staged, cv2)
            staged_map[staged.stem] = (item, source, h, w)

        cmd = [
            sys.executable,
            str(infer_script),
            "--modality",
            args.modality,
            "--image_dir",
            str(input_dir),
            "--output_dir",
            str(run_dir),
            "--seed",
            str(args.seed),
        ]
        if args.checkpoint:
            cmd += ["--checkpoint", str(args.checkpoint)]
        if target is not None:
            tw, th = target
            cmd += ["--width", str(tw), "--height", str(th)]

        emit(
            "marigold_group_start",
            modality=args.modality,
            group=group_index,
            groups=len(groups),
            items=len(members),
            inference_size_hw=[target[1], target[0]] if target else "native",
        )

        proc = subprocess.Popen(
            cmd,
            cwd=str(repo),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line.rstrip("\r\n"), flush=True)
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(
                f"Marigold V2 batch inference failed with code {rc} "
                f"for group {group_index}"
            )

        prediction_root = run_dir / "images" / "predictions_npy"
        predictions = {
            path.stem: path
            for path in prediction_root.rglob("*.npy")
        } if prediction_root.is_dir() else {}

        for stem, (item, source, source_h, source_w) in staged_map.items():
            prediction_path = predictions.get(stem)
            if prediction_path is None:
                raise RuntimeError(
                    f"Missing Marigold prediction for staged image {stem}"
                )

            out = Path(item["output_dir"]).resolve()
            out.mkdir(parents=True, exist_ok=True)
            stable_name, convention, pred_shape = normalize_prediction(
                args.modality,
                prediction_path,
                out,
                np,
            )

            metadata = {
                "schema": "sphysics.marigold_v2.v1",
                "provider": "huawei-bayerlab/marigold-v2",
                "modality": args.modality,
                "source_size_hw": [int(source_h), int(source_w)],
                "inference_size_hw": (
                    [int(target[1]), int(target[0])]
                    if target
                    else "native"
                ),
                "prediction_shape": pred_shape,
                "seed": int(args.seed),
                "checkpoint": (
                    str(args.checkpoint)
                    if args.checkpoint
                    else "official_default_for_modality"
                ),
                "convention": convention,
                "official_raw_prediction": str(prediction_path),
                "batch_model_resident_group": group_index,
            }
            (out / "meta.json").write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

            complete += 1
            emit(
                "batch_item_complete",
                task=f"marigold.{args.modality}",
                item_id=item["id"],
                progress=float(complete) / float(len(items)),
                prediction=stable_name,
            )

    emit(
        "batch_complete",
        task=f"marigold.{args.modality}",
        items=len(items),
        groups=len(groups),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

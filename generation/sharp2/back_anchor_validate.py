"""Validate a generated 180-degree Back Anchor before it can guide a 360 pipeline.

The validator is intentionally conservative and model-independent. It checks geometry that
can actually be supported by supplied masks plus one coarse lighting invariant:

- outer silhouette IoU against the prepared rear control;
- subject centroid and scale drift;
- top-of-subject (head/hair/shoulder) silhouette consistency;
- head/hair horizontal placement relative to the body;
- obvious screen-locked lighting (when the source contains a reliable lateral cue).

It cannot prove identity or detect a subtly turned face from a binary mask. Those remain
visual/model-specific checks. A failed or unvalidated Back Anchor must never be treated as
ground truth by Sharp2.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps


def _mask(path: str | Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path) as im:
        m = im.convert("L")
        if m.size != size:
            m = m.resize(size, Image.Resampling.NEAREST)
        return np.asarray(m) >= 128


def _rgb(path: str | Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(ImageOps.exif_transpose(im).convert("RGB"))


def _bbox(m: np.ndarray) -> tuple[int, int, int, int]:
    yy, xx = np.nonzero(m)
    if not len(xx):
        raise ValueError("empty subject mask")
    return int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, bool); b = np.asarray(b, bool)
    u = np.count_nonzero(a | b)
    return float(np.count_nonzero(a & b) / u) if u else 1.0


def _centroid(m: np.ndarray) -> tuple[float, float]:
    yy, xx = np.nonzero(m)
    if not len(xx):
        raise ValueError("empty mask")
    return float(xx.mean()), float(yy.mean())


def _lateral_contrast(rgb: np.ndarray, subject: np.ndarray) -> float:
    rgb = np.asarray(rgb, np.float32) / 255.0
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    x0, _, x1, _ = _bbox(subject); cx = (x0 + x1) / 2.0
    x = np.arange(subject.shape[1])[None, :]
    left = subject & (x < cx); right = subject & (x >= cx)
    if not left.any() or not right.any():
        return 0.0
    ml = float(np.mean(lum[left])); mr = float(np.mean(lum[right])); mean = max((ml + mr) * .5, 1e-6)
    return float((ml - mr) / mean)


def validate(control_manifest: str | Path, generated_image: str | Path, generated_mask: str | Path,
             *, min_silhouette_iou: float = .68, min_head_iou: float = .52,
             max_center_drift: float = .055, min_height_ratio: float = .90,
             max_height_ratio: float = 1.10, min_width_ratio: float = .82,
             max_width_ratio: float = 1.18, max_head_offset: float = .09,
             strict_lighting: bool = False) -> dict[str, Any]:
    control_manifest = Path(control_manifest).resolve()
    generated_image = Path(generated_image).resolve()
    generated_mask = Path(generated_mask).resolve()
    data = json.loads(control_manifest.read_text(encoding="utf-8"))
    controls = data.get("controls") or {}
    target_path = Path(controls.get("silhouette_image") or "")
    head_path = Path(controls.get("head_control_image") or "")
    if not target_path.is_file() or not head_path.is_file():
        raise FileNotFoundError("back-anchor control masks missing")
    rgb = _rgb(generated_image); h, w = rgb.shape[:2]; size = (w, h)
    target = _mask(target_path, size); head_target = _mask(head_path, size); got = _mask(generated_mask, size)

    bx0, by0, bx1, by1 = _bbox(target); gx0, gy0, gx1, gy1 = _bbox(got)
    tw, th = bx1 - bx0, by1 - by0; gw, gh = gx1 - gx0, gy1 - gy0
    tcx, tcy = _centroid(target); gcx, gcy = _centroid(got)
    diag = max(math.hypot(tw, th), 1.0)
    center_drift = math.hypot(gcx - tcx, gcy - tcy) / diag
    height_ratio = gh / max(th, 1); width_ratio = gw / max(tw, 1)
    sil_iou = _iou(target, got)

    # Compare only the vertical support of the prepared head/hair control. This catches
    # obvious head/hair mass drift without pretending a mask can determine face yaw.
    hy, hx = np.nonzero(head_target)
    if len(hx):
        y0, y1 = int(hy.min()), int(hy.max()) + 1
        head_got = np.zeros_like(got); head_got[y0:y1] = got[y0:y1]
        head_iou = _iou(head_target, head_got)
        tx, _ = _centroid(head_target); gx, _ = _centroid(head_got) if head_got.any() else (float("inf"), 0.0)
        head_offset = abs(gx - tx) / max(tw, 1)
    else:
        head_iou = 0.0; head_offset = float("inf")

    failures: list[str] = []
    if sil_iou < min_silhouette_iou: failures.append("silhouette_mismatch")
    if head_iou < min_head_iou: failures.append("head_hair_structure_mismatch")
    if center_drift > max_center_drift: failures.append("subject_center_drift")
    if not min_height_ratio <= height_ratio <= max_height_ratio: failures.append("subject_height_drift")
    if not min_width_ratio <= width_ratio <= max_width_ratio: failures.append("subject_width_drift")
    if head_offset > max_head_offset: failures.append("head_hair_horizontal_drift")

    cue = data.get("lighting_cue") or {}
    rear_contrast = _lateral_contrast(rgb, got)
    source_contrast = float(cue.get("source_lateral_contrast") or 0.0)
    lighting_checked = bool(cue.get("reliable"))
    screen_locked = False
    if lighting_checked:
        # A same-sign, non-trivial lateral contrast after a 180 camera orbit is a useful
        # warning that the generator kept image-space lighting attached to the screen.
        screen_locked = source_contrast * rear_contrast > 0 and min(abs(source_contrast), abs(rear_contrast)) >= .03
        if strict_lighting and screen_locked:
            failures.append("screen_locked_lighting")

    accepted = not failures
    return {
        "schema": "sharp2.back_anchor_validation.v1",
        "accepted": accepted,
        "control_manifest": str(control_manifest),
        "generated_image": str(generated_image),
        "generated_mask": str(generated_mask),
        "metrics": {
            "silhouette_iou": sil_iou,
            "head_hair_iou": head_iou,
            "center_drift_fraction": center_drift,
            "height_ratio": height_ratio,
            "width_ratio": width_ratio,
            "head_hair_horizontal_offset_fraction": head_offset,
            "source_lateral_lighting_contrast": source_contrast,
            "rear_lateral_lighting_contrast": rear_contrast,
            "lighting_checked": lighting_checked,
            "screen_locked_lighting": screen_locked,
        },
        "thresholds": {
            "min_silhouette_iou": min_silhouette_iou,
            "min_head_iou": min_head_iou,
            "max_center_drift": max_center_drift,
            "height_ratio": [min_height_ratio, max_height_ratio],
            "width_ratio": [min_width_ratio, max_width_ratio],
            "max_head_offset": max_head_offset,
            "strict_lighting": strict_lighting,
        },
        "failures": failures,
        "limitations": [
            "binary masks cannot prove identity",
            "binary masks cannot reliably detect subtle face/head yaw",
            "lighting check detects only obvious screen-locked lateral shading, not a full sun vector",
        ],
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("control_manifest")
    p.add_argument("generated_image")
    p.add_argument("generated_mask")
    p.add_argument("output")
    p.add_argument("--strict-lighting", action="store_true", help="reject obvious same-screen-side lateral lighting; diagnostic only by default")
    a = p.parse_args(argv)
    r = validate(a.control_manifest, a.generated_image, a.generated_mask, strict_lighting=a.strict_lighting)
    out = Path(a.output); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(json.dumps({"accepted": r["accepted"], "failures": r["failures"], "output": str(out.resolve())}, indent=2))
    return 0 if r["accepted"] else 3


if __name__ == "__main__":
    raise SystemExit(main())

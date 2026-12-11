"""Prepare conservative Back-Anchor controls for a 180-degree camera-only view.

This module is deliberately model-agnostic. It does not assume MiniMax node IDs and does
not generate an image itself. It turns an authoritative real-image subject mask into:

- source_subject_rgba.png: original RGB with authoritative alpha;
- silhouette_strict.png: horizontally mirrored full outer silhouette;
- silhouette_body.png: simplified mirrored silhouette for safer global shape control;
- head_hair_control.png: strict top-of-subject structural control;
- back_anchor_prompt.txt / back-anchor-control.json: explicit camera/occlusion/light policy.

The strict silhouette is a *shape hint*, never a claim about internal occlusion.  Hair,
hands, clothing and limbs remain fixed in subject coordinates and their visibility must be
recomputed from the opposite camera position.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps


def _load_mask(path: str | Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path) as im:
        m = im.convert("L")
        if m.size != size:
            m = m.resize(size, Image.Resampling.NEAREST)
        return np.asarray(m) >= 128


def _bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    yy, xx = np.nonzero(mask)
    if not len(xx):
        raise ValueError("subject mask is empty")
    return int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1


def _largest_component(mask: np.ndarray) -> np.ndarray:
    """Keep the largest 4-connected component without scipy/opencv."""
    m = np.asarray(mask, bool)
    h, w = m.shape
    seen = np.zeros_like(m)
    best: list[tuple[int, int]] = []
    # Iterative flood fill. Subject masks normally have only a handful of components.
    for y0, x0 in zip(*np.nonzero(m & ~seen)):
        if seen[y0, x0]:
            continue
        stack = [(int(y0), int(x0))]
        seen[y0, x0] = True
        comp: list[tuple[int, int]] = []
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        if len(comp) > len(best):
            best = comp
    out = np.zeros_like(m)
    if best:
        y, x = zip(*best)
        out[np.asarray(y), np.asarray(x)] = True
    return out


def _odd(v: int) -> int:
    v = max(1, int(v))
    return v if v % 2 else v + 1


def simplify_body(mask: np.ndarray, radius: int | None = None) -> np.ndarray:
    """Remove fragile fine silhouette details while preserving the body envelope.

    Work is intentionally done on a <=1024 px proxy so a 4K/8K source does not spend
    seconds in Python/Pillow morphology. The authoritative strict silhouette is retained
    separately; this output is only the safer coarse body envelope.
    """
    m = np.asarray(mask, bool)
    x0, y0, x1, y1 = _bbox(m)
    height = y1 - y0
    h, w = m.shape
    scale = min(1.0, 1024.0 / max(h, w))
    sw, sh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    im = Image.fromarray(m.astype(np.uint8) * 255)
    if (sw, sh) != (w, h):
        im = im.resize((sw, sh), Image.Resampling.NEAREST)
    if radius is None:
        radius_native = max(2, round(height * 0.006))
    else:
        radius_native = max(1, int(radius))
    radius_work = max(1, int(round(radius_native * scale)))
    k = _odd(2 * radius_work + 1)
    im = im.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))
    im = im.filter(ImageFilter.GaussianBlur(max(0.5, radius_work * 0.35)))
    if im.size != (w, h):
        im = im.resize((w, h), Image.Resampling.NEAREST)
    return np.asarray(im) >= 128


def head_hair_region(strict_mask: np.ndarray, fraction: float = 0.36, shoulder_pad: float = 0.06) -> np.ndarray:
    if not 0.15 <= fraction <= 0.60:
        raise ValueError("head fraction must be in [0.15, 0.60]")
    x0, y0, x1, y1 = _bbox(strict_mask)
    h = y1 - y0
    cut = min(y1, int(round(y0 + fraction * h + shoulder_pad * h)))
    out = np.zeros_like(strict_mask)
    out[y0:cut] = strict_mask[y0:cut]
    return out


def lighting_cue(rgb: np.ndarray, subject: np.ndarray) -> dict[str, Any]:
    """Estimate only a coarse lateral luminance cue from the real subject.

    This is metadata, not a photometric lighting solve. If the cue is weak we explicitly
    mark it unreliable so downstream prompting cannot overstate what was observed.
    """
    rgb = np.asarray(rgb, np.float32) / 255.0
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    x0, y0, x1, y1 = _bbox(subject)
    cx = (x0 + x1) / 2.0
    x = np.arange(subject.shape[1])[None, :]
    left = subject & (x < cx)
    right = subject & (x >= cx)
    ml = float(np.mean(lum[left])) if left.any() else float("nan")
    mr = float(np.mean(lum[right])) if right.any() else float("nan")
    mean = max((ml + mr) * 0.5, 1e-6) if math.isfinite(ml + mr) else 1.0
    contrast = (ml - mr) / mean if math.isfinite(ml) and math.isfinite(mr) else 0.0
    reliable = bool(math.isfinite(contrast) and abs(contrast) >= 0.035)
    return {
        "source_screen_left_mean_luma": ml if math.isfinite(ml) else None,
        "source_screen_right_mean_luma": mr if math.isfinite(mr) else None,
        "source_lateral_contrast": float(contrast) if math.isfinite(contrast) else 0.0,
        "expected_rear_screen_lateral_contrast_sign": -1 if contrast > 0 else (1 if contrast < 0 else 0),
        "reliable": reliable,
        "note": "coarse subject-side luminance cue only; not a recovered sun vector",
    }


def build_prompt(cue: dict[str, Any] | None = None) -> str:
    light_hint = ""
    if cue and cue.get("reliable"):
        c = float(cue.get("source_lateral_contrast", 0.0))
        if c > 0:
            light_hint = (
                "\nThe original subject is measurably brighter on screen-left. Because the camera moves to the exact "
                "opposite side while the world light stays fixed, do not preserve that screen-side pattern: the corresponding "
                "rear-view screen-right side should carry the related world-space illumination cue."
            )
        elif c < 0:
            light_hint = (
                "\nThe original subject is measurably brighter on screen-right. Because the camera moves to the exact "
                "opposite side while the world light stays fixed, do not preserve that screen-side pattern: the corresponding "
                "rear-view screen-left side should carry the related world-space illumination cue."
            )
    return (
        "Create the exact opposite rear-camera photograph of the same stationary person shown in Image 1.\n\n"
        "ONLY THE CAMERA MOVES. Move the camera exactly 180 degrees around the completely frozen subject. "
        "Do not rotate or re-pose the person. Preserve camera height, camera-to-subject distance, lens perspective, "
        "subject scale and framing.\n\n"
        "HEAD LOCK: the head, neck, shoulders and torso are one rigid frozen structure. Preserve head yaw, pitch and roll. "
        "Do not make the subject turn toward the new camera and do not make the subject look back.\n\n"
        "3D OCCLUSION: treat body, hands, arms, clothing and hair as fixed three-dimensional geometry. Recompute visibility "
        "from the opposite viewpoint. Do not preserve the original 2D layer ordering. A part physically on the rear side may "
        "become visible; a part physically on the front side may become hidden. Never relocate a part merely to match the old image.\n\n"
        "HANDS: preserve the exact physical hand and arm positions relative to the body, including anatomical left/right. "
        "If hands are behind the back they remain behind the back and become visible from the rear only where physically exposed. "
        "If they are on the front side they may become hidden by the torso. Do not mirror or reinterpret the pose.\n\n"
        "HAIR LOCK: preserve the exact hairstyle, length, volume, parting, left/right attachment and position relative to head, "
        "neck and shoulders. Hair is fixed 3D geometry. Do not redesign, flatten-mirror, swap sides or make the hair follow the camera.\n\n"
        "Image 2 is OUTER SILHOUETTE ONLY. Follow its global rear-view contour, but it must not override internal anatomy, "
        "head orientation, hand position, hair depth or occlusion ordering. Image 3 is a local head/hair structural control and "
        "should be followed for the placement of the cranium, hairstyle mass and shoulders without copying it as flat texture.\n\n"
        "WORLD-SPACE LIGHTING: the environment, sun and all light sources are stationary. The light does not rotate with the camera "
        "or subject. Recompute visible illumination and cast shadows from the new viewpoint under the same fixed world-space lighting. "
        "Do not mirror or preserve the original image-space highlight/shadow pattern."
        + light_hint
        + "\n\nENVIRONMENT: reveal the physically plausible unseen opposite side of the same location. Do not mirror or copy the original background.\n\n"
        "FINAL RULE: stationary subject, stationary hair, stationary hands, stationary environment, stationary sun; camera-only 180-degree orbit."
    )


def prepare(source_image: str | Path, subject_mask: str | Path, output_dir: str | Path,
            *, silhouette_mode: str = "body", head_fraction: float = 0.36,
            simplify_radius: int | None = None) -> dict[str, Any]:
    source_image = Path(source_image).resolve()
    subject_mask = Path(subject_mask).resolve()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=False)
    with Image.open(source_image) as im:
        rgb_im = ImageOps.exif_transpose(im).convert("RGB")
        rgb = np.asarray(rgb_im)
        size = rgb_im.size
    subject = _load_mask(subject_mask, size)
    strict = np.fliplr(subject)
    body = simplify_body(strict, simplify_radius)
    head = head_hair_region(strict, head_fraction)
    cue = lighting_cue(rgb, subject)

    rgba = np.dstack((rgb, subject.astype(np.uint8) * 255))
    Image.fromarray(rgba, "RGBA").save(out / "source_subject_rgba.png")
    Image.fromarray(strict.astype(np.uint8) * 255).save(out / "silhouette_strict.png")
    Image.fromarray(body.astype(np.uint8) * 255).save(out / "silhouette_body.png")
    Image.fromarray(head.astype(np.uint8) * 255).save(out / "head_hair_control.png")

    if silhouette_mode not in {"strict", "body"}:
        raise ValueError("silhouette_mode must be strict or body")
    selected = out / ("silhouette_strict.png" if silhouette_mode == "strict" else "silhouette_body.png")
    prompt = build_prompt(cue)
    (out / "back_anchor_prompt.txt").write_text(prompt, encoding="utf-8")
    x0, y0, x1, y1 = _bbox(subject)
    manifest = {
        "schema": "sharp2.back_anchor_control.v1",
        "source_image": str(source_image),
        "subject_mask": str(subject_mask),
        "image_size": list(size),
        "subject_bbox_xyxy": [x0, y0, x1, y1],
        "silhouette_mode": silhouette_mode,
        "controls": {
            "input_image": str(out / "source_subject_rgba.png"),
            "source_subject_rgba": str(out / "source_subject_rgba.png"),
            "source_original": str(source_image),
            "silhouette_image": str(selected),
            "silhouette_strict": str(out / "silhouette_strict.png"),
            "silhouette_body": str(out / "silhouette_body.png"),
            "head_control_image": str(out / "head_hair_control.png"),
        },
        "recommended_roles": {
            "input_image": "upright identity/clothing/texture/pose reference with authoritative alpha",
            "silhouette_image": "outer contour only; do not infer internal occlusion",
            "head_control_image": "head/hair/shoulder structure only; not texture",
        },
        "recommended_control_strength": {
            "silhouette": 0.60 if silhouette_mode == "body" else 0.50,
            "head_hair_structure": 0.72,
            "pose_if_present": 0.65,
        },
        "lighting_cue": cue,
        "prompt_file": str(out / "back_anchor_prompt.txt"),
        "prompt": prompt,
        "policy": {
            "camera_motion": "orbit_180",
            "subject_motion": "locked",
            "head_motion": "locked_to_torso",
            "occlusion": "recompute_3d",
            "hair": "fixed_3d_geometry",
            "hands": "fixed_body_coordinates",
            "lighting": "world_locked",
            "silhouette": "outer_contour_only",
        },
    }
    (out / "back-anchor-control.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source_image")
    p.add_argument("subject_mask")
    p.add_argument("output")
    p.add_argument("--silhouette-mode", choices=["body", "strict"], default="body")
    p.add_argument("--head-fraction", type=float, default=0.36)
    p.add_argument("--simplify-radius", type=int)
    a = p.parse_args(argv)
    r = prepare(a.source_image, a.subject_mask, a.output, silhouette_mode=a.silhouette_mode,
                head_fraction=a.head_fraction, simplify_radius=a.simplify_radius)
    print(json.dumps({"status": "prepared", "manifest": str(Path(a.output).resolve() / "back-anchor-control.json"),
                      "controls": r["controls"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

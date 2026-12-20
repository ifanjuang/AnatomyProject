"""Compare matched A/B/C renders against one declared held-out observation."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from region_crops import sha256


def _read_rgba(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode != "RGBA":
            raise ValueError(f"Expected RGBA PNG: {path}")
        return np.array(image)


def evaluate(manifest):
    manifest = Path(manifest)
    root = manifest.parent
    settings = json.loads(manifest.read_text(encoding="utf-8"))
    if settings["schema"] != "sharp2.held_out_detail/1":
        raise ValueError("Unexpected comparison schema")
    reference = _read_rgba(root / settings["reference_rgba"])
    held_out = sha256(root / settings["reserved_capture"])
    variants = [settings["variants"][name] for name in "ABC"]
    hashes = [{field: sha256(root / item[field]) for field in ("camera", "geometry", "appearance")}
              for item in variants]
    reference_camera = sha256(root / settings["reference_camera"])
    counts = [item["splat_count"] for item in variants]
    if any(item["camera"] != reference_camera for item in hashes):
        raise ValueError("All renders require the reserved view camera")
    if any(type(n) is not int or n <= 0 or n != counts[0] for n in counts):
        raise ValueError("All renders require the same declared positive splat count")
    if (hashes[0]["geometry"] != hashes[1]["geometry"] or hashes[1]["geometry"] == hashes[2]["geometry"]
            or hashes[0]["appearance"] == hashes[1]["appearance"] or hashes[1]["appearance"] != hashes[2]["appearance"]):
        raise ValueError("A/B must share geometry and B/C must share appearance. Each comparison must change its other input.")
    for item in variants:
        sources = item["sources"]
        if not isinstance(sources, list) or not sources or any(sha256(root / p) == held_out for p in sources):
            raise ValueError("Declared input captures must exclude the reserved capture")

    rendered = [_read_rgba(root / item["rgba"]) for item in variants]
    if any(image.shape != reference.shape for image in rendered):
        raise ValueError("Reference and renders must have identical image dimensions")
    images = [reference, *rendered]
    masks = [image[..., 3] >= 128 for image in images]
    if not np.array_equal(masks[1], masks[2]):
        raise ValueError("A/B must retain the same foreground silhouette")
    h, w = reference.shape[:2]
    regions = dict(settings.get("regions", {}))
    regions["full"] = [0, 0, w, h]
    result = {}
    for name, box in regions.items():
        x0, y0, x1, y1 = box
        if any(type(v) is not int for v in box) or not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
            raise ValueError(f"Invalid reference crop for {name}")
        area = np.s_[y0:y1, x0:x1]
        foreground = [mask[area] for mask in masks]
        common = np.logical_and.reduce(foreground)
        target = reference[area][common, :3].astype(float)
        reference_pixels = int(foreground[0].sum())
        rows = {}
        for label, image, mask in zip("ABC", rendered, foreground[1:]):
            union = int((foreground[0] | mask).sum())
            overlap = int((foreground[0] & mask).sum())
            rows[label] = dict(silhouette_iou=overlap/union if union else None,
                               foreground_recall=overlap/reference_pixels if reference_pixels else None,
                               rgb_mae_255=float(np.abs(image[area][common, :3] - target).mean())
                               if common.any() else None)
        result[name] = dict(common_rgb_pixels=int(common.sum()), reference_pixels=reference_pixels, variants=rows)
    return dict(schema="sharp2.held_out_detail_report/1", status="diagnostic_only", geometry_published=False,
                reference_camera_sha256=reference_camera, reserved_capture_sha256=held_out, splat_count=counts[0],
                input_sha256=dict(zip("ABC", hashes)), regions=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(args.manifest)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")

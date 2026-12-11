from __future__ import annotations

import argparse
import json
import math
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
    p.add_argument("--engine", required=True, choices=["sapiens", "ml_sharp"])
    p.add_argument("--source-image", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--sapiens-pointmap")
    p.add_argument("--sapiens-pointmap-meta")
    p.add_argument("--depth-pro2")
    p.add_argument("--depth-pro2-meta")
    p.add_argument("--labels")
    p.add_argument("--dp2-macro-weight", type=float, default=0.65)
    p.add_argument("--sapiens-detail-strength", type=float, default=0.35)
    p.add_argument("--detail-sigma-px", type=float, default=3.0)
    return p.parse_args()


def _resize_scalar(arr, h: int, w: int, cv2, np):
    arr = np.asarray(arr, dtype=np.float32)
    if arr.shape == (h, w):
        return arr
    return cv2.resize(arr, (w, h), interpolation=cv2.INTER_LINEAR)


def _resize_labels(path: str | None, h: int, w: int, cv2, np):
    if not path:
        return np.ones((h, w), dtype=bool)
    labels = np.load(path)
    if labels.shape != (h, w):
        labels = cv2.resize(labels.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    return labels != 0


def _rays_from_depth(depth, focal_px: float, source_h: int, source_w: int, cv2, np):
    h, w = depth.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if w > 1:
        u = xx * float(source_w - 1) / float(w - 1)
    else:
        u = np.full_like(xx, 0.5 * (source_w - 1))
    if h > 1:
        v = yy * float(source_h - 1) / float(h - 1)
    else:
        v = np.full_like(yy, 0.5 * (source_h - 1))
    cx = 0.5 * float(source_w - 1)
    cy = 0.5 * float(source_h - 1)
    x = (u - cx) * depth / float(focal_px)
    y = (v - cy) * depth / float(focal_px)
    return np.stack([x, y, depth], axis=-1).astype(np.float32)


def main() -> int:
    args = parse_args()
    import cv2
    import numpy as np

    source = cv2.imread(str(Path(args.source_image).resolve()), cv2.IMREAD_COLOR)
    if source is None:
        raise FileNotFoundError(args.source_image)
    source_h, source_w = source.shape[:2]

    sap_xyz = None
    sap_meta = None
    if args.sapiens_pointmap:
        pm = np.load(args.sapiens_pointmap)
        sap_xyz = np.asarray(pm["xyz"], dtype=np.float32)
        if args.sapiens_pointmap_meta:
            sap_meta = json.loads(Path(args.sapiens_pointmap_meta).read_text(encoding="utf-8"))

    dp_depth = None
    dp_focal = None
    dp_meta = None
    if args.depth_pro2:
        dp = np.load(args.depth_pro2)
        dp_depth = np.asarray(dp["depth"], dtype=np.float32)
        dp_focal = float(np.asarray(dp["focallength_px"]).reshape(-1)[0])
        if args.depth_pro2_meta:
            dp_meta = json.loads(Path(args.depth_pro2_meta).read_text(encoding="utf-8"))

    if sap_xyz is None and dp_depth is None:
        raise RuntimeError("Observed geometry requires Sapiens Pointmap and/or Depth Pro 2")

    if sap_xyz is not None:
        h, w = sap_xyz.shape[:2]
    else:
        h, w = dp_depth.shape

    mask = _resize_labels(args.labels, h, w, cv2, np)
    agreement = np.ones((h, w), dtype=np.float32)
    scale_sapiens_to_dp2 = 1.0

    if dp_depth is not None:
        dp_resampled = _resize_scalar(dp_depth, h, w, cv2, np)
        valid_dp = np.isfinite(dp_resampled) & (dp_resampled > 1e-6)
    else:
        dp_resampled = None
        valid_dp = np.zeros((h, w), dtype=bool)

    if sap_xyz is not None:
        sap_z = sap_xyz[..., 2]
        valid_sap = np.isfinite(sap_xyz).all(axis=2) & np.isfinite(sap_z) & (sap_z > 1e-6)
    else:
        sap_z = None
        valid_sap = np.zeros((h, w), dtype=bool)

    if sap_xyz is not None and dp_resampled is not None:
        common = mask & valid_sap & valid_dp
        if np.count_nonzero(common) >= 64:
            ratios = dp_resampled[common] / np.clip(sap_z[common], 1e-6, None)
            ratios = ratios[np.isfinite(ratios) & (ratios > 0)]
            if ratios.size:
                lo, hi = np.quantile(ratios, [0.1, 0.9])
                trimmed = ratios[(ratios >= lo) & (ratios <= hi)]
                if trimmed.size:
                    scale_sapiens_to_dp2 = float(np.median(trimmed))

        sap_z_aligned = sap_z * scale_sapiens_to_dp2
        sigma = max(0.0, float(args.detail_sigma_px))
        if sigma > 0:
            low = cv2.GaussianBlur(
                sap_z_aligned.astype(np.float32),
                (0, 0),
                sigmaX=sigma,
                sigmaY=sigma,
                borderType=cv2.BORDER_REPLICATE,
            )
        else:
            low = sap_z_aligned
        residual = sap_z_aligned - low

        macro_weight = float(np.clip(args.dp2_macro_weight, 0.0, 1.0))
        detail_strength = float(max(0.0, args.sapiens_detail_strength))
        base = (1.0 - macro_weight) * sap_z_aligned + macro_weight * dp_resampled
        final_depth = base + macro_weight * detail_strength * residual

        # Do not let invalid values from one provider poison a valid observation.
        only_sap = valid_sap & ~valid_dp
        only_dp = valid_dp & ~valid_sap
        final_depth[only_sap] = sap_z_aligned[only_sap]
        final_depth[only_dp] = dp_resampled[only_dp]
        final_depth[~(valid_sap | valid_dp)] = np.nan

        log_ratio = np.zeros((h, w), dtype=np.float32)
        both = valid_sap & valid_dp
        log_ratio[both] = np.abs(
            np.log(np.clip(sap_z_aligned[both], 1e-6, None) / np.clip(dp_resampled[both], 1e-6, None))
        )
        agreement[both] = np.exp(-log_ratio[both] / 0.12).astype(np.float32)
        agreement[only_sap | only_dp] = 0.5

        xyz = _rays_from_depth(final_depth, dp_focal, source_h, source_w, cv2, np)
        source_representation = "Sapiens2 Pointmap + Depth Pro 2 metric fusion"
        metric_source = "depth_pro2_with_sapiens_detail"
        camera_focal = dp_focal
    elif dp_resampled is not None:
        xyz = _rays_from_depth(dp_resampled, dp_focal, source_h, source_w, cv2, np)
        final_depth = dp_resampled
        source_representation = (
            "Depth Pro 2 metric structural surface for ml-sharp"
            if args.engine == "ml_sharp"
            else "Depth Pro 2 metric point surface"
        )
        metric_source = "depth_pro2"
        camera_focal = dp_focal
    else:
        xyz = sap_xyz.astype(np.float32)
        final_depth = xyz[..., 2].astype(np.float32)
        source_representation = "Sapiens2 Pointmap metric camera-space XYZ"
        metric_source = "sapiens2_pointmap"
        camera_focal = None

    out = Path(args.output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    arrays = {
        "xyz": xyz.astype(np.float32),
        "depth": final_depth.astype(np.float32),
        "provider_agreement": agreement.astype(np.float16),
        "sapiens_to_dp2_scale": np.asarray([scale_sapiens_to_dp2], dtype=np.float32),
    }
    if camera_focal is not None:
        arrays["focallength_px"] = np.asarray([camera_focal], dtype=np.float32)
    np.savez_compressed(out / "observed_geometry.npz", **arrays)

    meta = {
        "schema": "humanasset.observed_geometry.v1",
        "geometry_engine": args.engine,
        "source_representation": source_representation,
        "source_size_hw": [int(source_h), int(source_w)],
        "raster_size_hw": [int(h), int(w)],
        "coordinate_space": "camera",
        "camera_convention": "OpenCV: x right, y down, z forward",
        "metric": True,
        "metric_source": metric_source,
        "focallength_px": camera_focal,
        "sapiens_to_dp2_scale": scale_sapiens_to_dp2,
        "dp2_macro_weight": float(args.dp2_macro_weight),
        "sapiens_detail_strength": float(args.sapiens_detail_strength),
        "detail_sigma_px": float(args.detail_sigma_px),
        "role": (
            "visual_and_structural"
            if args.engine == "sapiens"
            else "structural_proxy_only; native ml-sharp Gaussian geometry remains visual truth"
        ),
        "sapiens_pointmap_meta": sap_meta,
        "depth_pro2_meta": dp_meta,
    }
    (out / "observed_geometry_meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    emit(
        "phase",
        phase="observed_geometry",
        progress=1.0,
        representation=source_representation,
        metric_source=metric_source,
        sapiens_to_dp2_scale=scale_sapiens_to_dp2,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

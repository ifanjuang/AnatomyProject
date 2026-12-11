"""Export VGGT-Omega few-view geometry as a native COLMAP/LichtFeld dataset.

The exporter does not run COLMAP SfM.  It writes VGGT camera poses directly,
optionally creates a confidence-filtered VGGT depth point-cloud seed for
LichtFeld, and can embed validated pairwise RoMa tracks for a later pycolmap BA.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import struct
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from vggt_geometry import load_geometry, native_intrinsics, camera_center
from multiview_graph import build_graph
from roma_tracks import build_pairwise_tracks


def rotation_to_qvec(R: np.ndarray) -> np.ndarray:
    """COLMAP Hamilton quaternion [qw,qx,qy,qz] for world-to-camera R.

    Algebra matches COLMAP's canonical Python read/write-model helper.
    """
    R=np.asarray(R,dtype=np.float64)
    if R.shape!=(3,3) or not np.isfinite(R).all():
        raise ValueError("invalid rotation")
    if not np.allclose(R.T@R,np.eye(3),atol=1e-6) or not np.isclose(np.linalg.det(R),1.0,atol=1e-6):
        raise ValueError("rotation must be proper orthonormal")
    Rxx,Ryx,Rzx,Rxy,Ryy,Rzy,Rxz,Ryz,Rzz=R.flat
    K=np.array([
        [Rxx-Ryy-Rzz,0,0,0],
        [Ryx+Rxy,Ryy-Rxx-Rzz,0,0],
        [Rzx+Rxz,Rzy+Ryz,Rzz-Rxx-Ryy,0],
        [Ryz-Rzy,Rzx-Rxz,Rxy-Ryx,Rxx+Ryy+Rzz],
    ],dtype=np.float64)/3.0
    vals,vecs=np.linalg.eigh(K)
    q=vecs[[3,0,1,2],np.argmax(vals)]
    if q[0]<0:q=-q
    return q/np.linalg.norm(q)


def _preprocess_rgb(path: str | Path, *, mode: str, image_resolution: int,
                    common_hw: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    with Image.open(path) as src:
        if src.mode == "RGBA":
            bg = Image.new("RGBA", src.size, (255, 255, 255, 255))
            src = Image.alpha_composite(bg, src)
        image = src.convert("RGB")
    width, height = image.size
    ar = height / max(width, 1)
    if ar < 0.5:
        crop_width = min(width, max(1, int(round(height / 0.5))))
        left = max((width - crop_width) // 2, 0)
        image = image.crop((left, 0, left + crop_width, height))
    elif ar > 2.0:
        crop_height = min(height, max(1, int(round(width * 2.0))))
        top = max((height - crop_height) // 2, 0)
        image = image.crop((0, top, width, top + crop_height))
    width, height = image.size
    ar = height / max(width, 1)
    patch = 16
    if mode == "balanced":
        tokens = (int(image_resolution) // patch) ** 2
        wp = max(1, int(np.round(np.sqrt(tokens / ar))))
        hp = max(1, int(np.round(tokens / wp)))
        target_h, target_w = hp * patch, wp * patch
    elif mode == "max_size":
        def rm(v):
            return max(patch, int(np.round(float(v) / patch)) * patch)
        if ar >= 1:
            target_h, target_w = int(image_resolution), rm(image_resolution / ar)
        else:
            target_w, target_h = int(image_resolution), rm(image_resolution * ar)
    else:
        raise ValueError("unsupported VGGT mode")
    image = image.resize((target_w, target_h), Image.Resampling.BICUBIC)
    rgb = np.asarray(image, dtype=np.uint8)
    H, W = map(int, common_hw)
    if target_h > H or target_w > W:
        raise ValueError("preprocessed image is larger than VGGT common frame")
    top = (H - target_h) // 2; left = (W - target_w) // 2
    canvas = np.full((H, W, 3), 255, np.uint8)
    valid = np.zeros((H, W), bool)
    canvas[top:top + target_h, left:left + target_w] = rgb
    valid[top:top + target_h, left:left + target_w] = True
    return canvas, valid


def _unproject(depth: np.ndarray, K: np.ndarray, ext: np.ndarray) -> np.ndarray:
    H, W = depth.shape
    u, v = np.meshgrid(np.arange(W, dtype=np.float64), np.arange(H, dtype=np.float64))
    fx, fy = float(K[0, 0]), float(K[1, 1]); cx, cy = float(K[0, 2]), float(K[1, 2])
    cam = np.stack(((u - cx) * depth / fx, (v - cy) * depth / fy, depth), axis=-1)
    R, t = ext[:, :3], ext[:, 3]
    C = -R.T @ t
    return cam @ R + C


def _write_point_ply(path: Path, xyz: np.ndarray, rgb: np.ndarray) -> None:
    xyz = np.asarray(xyz, np.float32); rgb = np.asarray(rgb, np.uint8)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or rgb.shape != xyz.shape:
        raise ValueError("invalid point cloud arrays")
    header = ("ply\nformat binary_little_endian 1.0\n"
              f"element vertex {len(xyz)}\n"
              "property float x\nproperty float y\nproperty float z\n"
              "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n").encode("ascii")
    dtype = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("r", "u1"), ("g", "u1"), ("b", "u1")])
    arr = np.empty(len(xyz), dtype=dtype)
    arr["x"], arr["y"], arr["z"] = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    arr["r"], arr["g"], arr["b"] = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    with path.open("wb") as f:
        f.write(header); arr.tofile(f)


def build_vggt_seed(geometry_npz: str | Path, cameras_json: str | Path,
                    *, max_points: int = 250_000, confidence_quantile: float = 0.65) -> dict[str, Any]:
    if max_points < 1:
        raise ValueError("max_points must be positive")
    if not 0 <= confidence_quantile < 1:
        raise ValueError("confidence_quantile must be in [0,1)")
    meta = json.loads(Path(cameras_json).read_text(encoding="utf-8"))
    g = load_geometry(geometry_npz)
    images = [str(Path(x).resolve()) for x in meta.get("images", [])]
    if len(images) != len(g["extrinsics"]):
        raise ValueError("VGGT image/camera count mismatch")
    common = meta.get("preprocessed_hw")
    if not (isinstance(common, list) and len(common) == 2):
        raise ValueError("VGGT camera metadata lacks preprocessed_hw")
    mode = str(meta.get("mode", "balanced")); resolution = int(meta.get("image_resolution", 512))
    pts: list[np.ndarray] = []; cols: list[np.ndarray] = []; scores: list[np.ndarray] = []
    per_view_budget = max(256, int(math.ceil(max_points * 1.5 / max(len(images), 1))))
    per_view: list[dict[str, Any]] = []
    for i, path in enumerate(images):
        depth = np.asarray(g["depth"][i], np.float64)
        conf = np.asarray(g["depth_conf"][i], np.float64)
        rgb, content = _preprocess_rgb(path, mode=mode, image_resolution=resolution, common_hw=tuple(common))
        valid = content & np.isfinite(depth) & (depth > 0) & np.isfinite(conf)
        if int(valid.sum()) < 16:
            per_view.append({"index": i, "points": 0, "reason": "insufficient_valid_depth"}); continue
        threshold = float(np.quantile(conf[valid], confidence_quantile))
        selected = valid & (conf >= threshold)
        ids = np.flatnonzero(selected)
        if len(ids) > per_view_budget:
            # Deterministic confidence-first *spatial* reduction.  Equal-confidence
            # maps must not collapse to the first scanlines.
            yy, xx = np.unravel_index(ids, selected.shape)
            cells = max(4, int(round(math.sqrt(per_view_budget / 2))))
            gx = np.clip((xx / max(selected.shape[1], 1) * cells).astype(int), 0, cells - 1)
            gy = np.clip((yy / max(selected.shape[0], 1) * cells).astype(int), 0, cells - 1)
            flat_conf = conf.ravel()[ids]
            order = np.argsort(-flat_conf, kind="stable")
            per_cell = max(1, int(math.ceil(per_view_budget / max(cells * cells, 1))))
            counts = {}
            chosen = []
            for oi in order:
                key = (int(gx[oi]), int(gy[oi]))
                if counts.get(key, 0) >= per_cell:
                    continue
                counts[key] = counts.get(key, 0) + 1
                chosen.append(int(oi))
                if len(chosen) >= per_view_budget:
                    break
            ids = ids[np.asarray(chosen, dtype=int)]
        world = _unproject(depth, g["intrinsics"][i], g["extrinsics"][i]).reshape(-1, 3)[ids]
        color = rgb.reshape(-1, 3)[ids]
        score = conf.ravel()[ids]
        finite = np.isfinite(world).all(1)
        pts.append(world[finite]); cols.append(color[finite]); scores.append(score[finite])
        per_view.append({"index": i, "points": int(finite.sum()), "confidence_threshold": threshold})
    if not pts or sum(len(x) for x in pts) == 0:
        return {"points": np.empty((0, 3), np.float32), "colors": np.empty((0, 3), np.uint8), "per_view": per_view}
    xyz = np.concatenate(pts, axis=0); rgb = np.concatenate(cols, axis=0); score = np.concatenate(scores, axis=0)
    # Confidence-first voxel dedupe.  The voxel scale is relative because VGGT scene units are relative.
    if len(xyz) > max_points:
        lo = np.quantile(xyz, 0.01, axis=0); hi = np.quantile(xyz, 0.99, axis=0)
        diag = float(np.linalg.norm(hi - lo))
        voxel = max(diag / 512.0, 1e-8)
        key = np.floor((xyz - lo) / voxel).astype(np.int64)
        order = np.argsort(-score, kind="stable")
        _, first = np.unique(key[order], axis=0, return_index=True)
        keep = order[np.sort(first)]
        if len(keep) > max_points:
            keep = keep[np.argsort(-score[keep], kind="stable")[:max_points]]
        xyz, rgb, score = xyz[keep], rgb[keep], score[keep]
    return {"points": xyz.astype(np.float32), "colors": rgb.astype(np.uint8), "scores": score.astype(np.float32), "per_view": per_view}


def _copy_image(src: Path, dst: Path) -> None:
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _camera_rows(geometry_npz: str | Path, cameras_json: str | Path) -> tuple[list[str], list[dict[str, Any]]]:
    meta = json.loads(Path(cameras_json).read_text(encoding="utf-8"))
    g = load_geometry(geometry_npz)
    images = [str(Path(x).resolve()) for x in meta.get("images", [])]
    if len(images) != len(g["extrinsics"]):
        raise ValueError("VGGT image/camera count mismatch")
    cams = []
    for i in range(len(images)):
        ni = native_intrinsics(cameras_json, i)
        K = np.array([[ni["fx"], 0.0, ni["cx"]], [0.0, ni["fy"], ni["cy"]], [0.0, 0.0, 1.0]], float)
        ext = np.asarray(g["extrinsics"][i], float)
        R, t = ext[:, :3], ext[:, 3]
        cams.append({"K": K, "R": R, "t": t, "width": int(ni["image_size"][0]), "height": int(ni["image_size"][1])})
    return images, cams


def _write_colmap_text(sparse: Path, image_names: list[str], cameras: list[dict[str, Any]],
                       tracks: list[dict[str, Any]] | None = None) -> None:
    cameras_txt = ["# Camera list with one line of data per camera:", "# CAMERA_ID, MODEL, WIDTH, HEIGHT, PARAMS[]"]
    for i, c in enumerate(cameras, 1):
        K = c["K"]
        cameras_txt.append(f"{i} PINHOLE {c['width']} {c['height']} {K[0,0]:.17g} {K[1,1]:.17g} {K[0,2]:.17g} {K[1,2]:.17g}")
    (sparse / "cameras.txt").write_text("\n".join(cameras_txt) + "\n", encoding="utf-8")

    observations: list[list[tuple[float, float, int]]] = [[] for _ in image_names]
    points_rows: list[str] = []
    if tracks:
        for pid, track in enumerate(tracks, 1):
            obs_pairs = []
            for obs in track["observations"]:
                idx = int(obs["image_index"])
                x, y = map(float, obs["xy"])
                p2d_idx = len(observations[idx])
                observations[idx].append((x, y, pid))
                obs_pairs.extend((idx + 1, p2d_idx))
            x, y, z = map(float, track["xyz"]); r, g, b = map(int, track["rgb"])
            tail = " ".join(str(v) for v in obs_pairs)
            points_rows.append(f"{pid} {x:.17g} {y:.17g} {z:.17g} {r} {g} {b} {float(track['error']):.9g} {tail}")

    lines = ["# Image list with two lines of data per image:", "# IMAGE_ID, QW, QX, QY, QZ, TX, TY, TZ, CAMERA_ID, NAME", "# POINTS2D[] as (X, Y, POINT3D_ID)"]
    for i, (name, c) in enumerate(zip(image_names, cameras), 1):
        q = rotation_to_qvec(c["R"]); t = c["t"]
        lines.append(f"{i} {q[0]:.17g} {q[1]:.17g} {q[2]:.17g} {q[3]:.17g} {t[0]:.17g} {t[1]:.17g} {t[2]:.17g} {i} {name}")
        lines.append(" ".join(f"{x:.9g} {y:.9g} {pid}" for x, y, pid in observations[i - 1]))
    (sparse / "images.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if tracks:
        header = ["# 3D point list with one line of data per point:", "# POINT3D_ID, X, Y, Z, R, G, B, ERROR, TRACK[] as (IMAGE_ID, POINT2D_IDX)"]
        (sparse / "points3D.txt").write_text("\n".join(header + points_rows) + "\n", encoding="utf-8")


def export_dataset(geometry_npz: str | Path, cameras_json: str | Path, output_dir: str | Path,
                   *, graph_manifest: str | Path | None = None,
                   max_seed_points: int = 250_000,
                   confidence_quantile: float = 0.65,
                   include_seed: bool = True,
                   include_ba_tracks: bool = True,
                   overwrite: bool = False) -> dict[str, Any]:
    out = Path(output_dir).resolve()
    if out.exists():
        if not overwrite:
            raise FileExistsError(out)
        shutil.rmtree(out)
    images_dir = out / "images"; sparse = out / "sparse" / "0"
    images_dir.mkdir(parents=True); sparse.mkdir(parents=True)
    images, cams = _camera_rows(geometry_npz, cameras_json)
    names = []
    for i, src_s in enumerate(images):
        src = Path(src_s)
        suffix = src.suffix.lower() if src.suffix else ".png"
        name = f"{i:04d}_{src.stem}{suffix}"
        _copy_image(src, images_dir / name); names.append(name)

    graph = None; tracks = None; track_report = None
    if graph_manifest is not None:
        data = json.loads(Path(graph_manifest).read_text(encoding="utf-8"))
        graph = build_graph(data.get("images", images), data.get("edges", []))
        if include_ba_tracks and graph["ba_recommendation"]["enabled"]:
            tracks, track_report = build_pairwise_tracks(images, cams, graph)
            if len(tracks) < 64:
                graph["ba_recommendation"] = {"enabled": False, "reason": "insufficient_triangulated_tracks", "mode": "vggt_only"}
                tracks = None
    _write_colmap_text(sparse, names, cams, tracks)

    seed_report = None
    if include_seed:
        seed = build_vggt_seed(geometry_npz, cameras_json, max_points=max_seed_points, confidence_quantile=confidence_quantile)
        if len(seed["points"]):
            _write_point_ply(sparse / "points3D.ply", seed["points"], seed["colors"])
        seed_report = {"points": int(len(seed["points"])), "per_view": seed["per_view"], "confidence_quantile": float(confidence_quantile)}

    views = []
    for i, (src, name, c) in enumerate(zip(images, names, cams)):
        R, t, K = c["R"], c["t"], c["K"]
        c2w = np.eye(4); c2w[:3, :3] = R.T; c2w[:3, 3] = camera_center(np.column_stack((R, t)))
        views.append({"index": i, "source_image": src, "image": f"images/{name}", "K": K.tolist(), "R": R.tolist(), "t": t.tolist(), "camera_to_world": c2w.tolist()})
    manifest = {
        "version": 1,
        "convention": "opencv_world_to_camera",
        "geometry_source": "vggt-omega",
        "dataset_format": "colmap-text",
        "views": views,
        "seed": seed_report,
        "graph": graph,
        "ba_tracks": {"count": int(len(tracks or [])), "edges": track_report} if graph is not None else None,
        "lichtfeld_note": "LichtFeld prioritizes points3D.ply as the training seed while cameras/images remain COLMAP-native.",
    }
    (out / "sharp2_multiview.json").write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    return manifest


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("geometry_npz"); p.add_argument("cameras_json"); p.add_argument("output")
    p.add_argument("--graph-manifest")
    p.add_argument("--max-seed-points", type=int, default=250_000)
    p.add_argument("--confidence-quantile", type=float, default=0.65)
    p.add_argument("--no-seed", action="store_true")
    p.add_argument("--no-ba-tracks", action="store_true")
    p.add_argument("--overwrite", action="store_true")
    a = p.parse_args(argv)
    report = export_dataset(a.geometry_npz, a.cameras_json, a.output, graph_manifest=a.graph_manifest,
                            max_seed_points=a.max_seed_points, confidence_quantile=a.confidence_quantile,
                            include_seed=not a.no_seed, include_ba_tracks=not a.no_ba_tracks, overwrite=a.overwrite)
    print(json.dumps({"views": len(report["views"]), "seed_points": (report["seed"] or {}).get("points", 0),
                      "ba": (report.get("graph") or {}).get("ba_recommendation")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import time
from pathlib import Path
from typing import Any

MAGIC = b"SAPP0001"
FORMAT_VERSION = 1
ENDIAN_MARKER = 0x01020304
HEADER_SIZE = 64
ALIGNMENT = 64
HEADER_STRUCT = struct.Struct("<8sIIQQQQ16s")

SURFACE_ARRAYS = [
    "vertices",
    "faces",
    "uv_source_top_left",
    "normal_phys",
    "normal_geom",
    "normal_sapiens",
    "normal_agreement",
    "geometry_confidence",
    "provider_agreement",
    "semantic_label",
    "semantic_entropy",
    "alpha",
    "source_grid_xy",
]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--surface")
    p.add_argument("--surface-meta")
    p.add_argument("--geometry-engine", required=True, choices=["sapiens", "ml_sharp"])
    p.add_argument("--native-geometry")
    p.add_argument("--native-geometry-meta")
    p.add_argument("--observed-geometry-meta")
    p.add_argument("--scale-lock")
    p.add_argument("--source-image", required=True)
    p.add_argument("--source-sha256", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--render-priors")
    p.add_argument("--render-priors-meta")
    p.add_argument(
        "--albedo-provider",
        choices=["none", "sapiens", "marigold"],
        default="none",
    )
    p.add_argument("--sapiens-albedo")
    p.add_argument("--sapiens-albedo-meta")
    p.add_argument(
        "--roughness-provider",
        choices=["none", "genesis9", "semantic"],
        default="none",
    )
    p.add_argument("--genesis9-roughness")
    p.add_argument("--genesis9-roughness-meta")
    p.add_argument("--marigold-depth")
    p.add_argument("--marigold-depth-meta")
    p.add_argument("--marigold-normal")
    p.add_argument("--marigold-normal-meta")
    p.add_argument("--marigold-albedo")
    p.add_argument("--marigold-albedo-meta")
    return p.parse_args()


def align_up(value: int) -> int:
    return (value + ALIGNMENT - 1) // ALIGNMENT * ALIGNMENT


def normalized_array(array, np):
    arr = np.asarray(array)
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif arr.dtype.kind == "f":
        arr = arr.astype(np.float16 if arr.dtype.itemsize <= 2 else np.float32, copy=False)
    elif arr.dtype.kind == "i":
        if arr.size and (int(arr.min()) < -(2**31) or int(arr.max()) > 2**31 - 1):
            raise OverflowError("Integer appearance array exceeds int32")
        arr = arr.astype(np.int32, copy=False)
    elif arr.dtype.kind == "u":
        if arr.dtype.itemsize == 1:
            arr = arr.astype(np.uint8, copy=False)
        else:
            if arr.size and int(arr.max()) > 2**31 - 1:
                raise OverflowError("Unsigned appearance array exceeds int32")
            arr = arr.astype(np.int32, copy=False)
    else:
        raise TypeError(f"Unsupported appearance dtype: {arr.dtype}")

    return np.ascontiguousarray(arr.astype(arr.dtype.newbyteorder("<"), copy=False))


def dtype_code(dtype, np) -> str:
    dt = np.dtype(dtype)
    if dt.kind == "f" and dt.itemsize == 2:
        return "f16"
    if dt.kind == "f" and dt.itemsize == 4:
        return "f32"
    if dt.kind == "i" and dt.itemsize == 4:
        return "i32"
    if dt.kind == "u" and dt.itemsize == 1:
        return "u8"
    raise TypeError(f"Unsupported normalized dtype: {dt}")


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(8 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_json(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    args = parse_args()
    import numpy as np

    scale_meta = load_json(args.scale_lock) or {
        "schema": "humanasset.scale_lock.v1",
        "locked": True,
        "status": "implicit_identity",
        "global_scale_factor": 1.0,
        "meters_per_input_unit": 1.0,
        "confidence": 0.0,
        "scale_hash": None,
    }
    scale_factor = float(scale_meta.get("global_scale_factor", 1.0))
    if not (scale_factor > 0.0):
        raise ValueError(f"Invalid global scale factor: {scale_factor}")

    arrays: list[tuple[str, Any]] = []
    surface_meta: dict[str, Any] | None = None
    if args.surface:
        surface_path = Path(args.surface)
        if not surface_path.is_file():
            raise FileNotFoundError(surface_path)
        surface = np.load(surface_path)
        for name in SURFACE_ARRAYS:
            if name in surface:
                value = surface[name]
                if name == "vertices":
                    value = np.asarray(value, dtype=np.float32) * scale_factor
                arrays.append((f"surface.{name}", normalized_array(value, np)))
        if args.surface_meta:
            surface_meta = json.loads(Path(args.surface_meta).read_text(encoding="utf-8"))

    native_geometry: dict[str, Any] | None = None
    if args.native_geometry:
        native_path = Path(args.native_geometry).resolve()
        if not native_path.is_file():
            raise FileNotFoundError(native_path)
        native_geometry = {
            "path": str(native_path),
            "sha256": file_sha256(native_path),
            "global_scale_factor": scale_factor,
            "scale_application": (
                "Apply as a uniform transform to Gaussian positions and Gaussian spatial scales."
            ),
        }
        if args.native_geometry_meta:
            native_geometry["metadata"] = load_json(args.native_geometry_meta)

    observed_geometry_meta = load_json(args.observed_geometry_meta)
    if not arrays and native_geometry is None:
        raise RuntimeError("Appearance package requires a surface and/or native geometry")

    render_priors_meta: dict[str, Any] | None = None
    if args.render_priors:
        render_path = Path(args.render_priors)
        if not render_path.is_file():
            raise FileNotFoundError(render_path)
        render_archive = np.load(render_path)
        for name in (
            "sss_mask",
            "specular_ue",
            "skin_probability",
            "foreground_probability",
        ):
            if name in render_archive:
                arrays.append(
                    (f"render.{name}", normalized_array(render_archive[name], np))
                )
        render_priors_meta = load_json(args.render_priors_meta)

    roughness_meta: dict[str, Any] | None = None
    roughness_source: str | None = None

    if args.roughness_provider == "genesis9":
        if not args.genesis9_roughness:
            raise RuntimeError(
                "Roughness provider is Genesis 9 but no "
                "--genesis9-roughness was supplied"
            )
        path = Path(args.genesis9_roughness)
        if not path.is_file():
            raise FileNotFoundError(path)
        roughness = np.asarray(np.load(path), dtype=np.float32)
        if roughness.ndim > 2 and roughness.shape[-1] == 1:
            roughness = roughness[..., 0]
        if roughness.ndim != 2:
            raise RuntimeError(
                f"Genesis 9 roughness must be a scalar raster [H,W], got "
                f"{roughness.shape}"
            )
        if not np.isfinite(roughness).all():
            raise RuntimeError("Genesis 9 roughness contains non-finite values")
        roughness = np.clip(roughness, 0.0, 1.0)
        arrays.append(("render.roughness", normalized_array(roughness, np)))
        roughness_meta = load_json(args.genesis9_roughness_meta) or {}
        roughness_source = "genesis9_transferred"

    elif args.roughness_provider == "semantic":
        if not args.render_priors:
            raise RuntimeError(
                "Semantic Roughness requires --render-priors"
            )
        render_archive = np.load(Path(args.render_priors))
        if "roughness_semantic" not in render_archive:
            raise RuntimeError(
                "Render priors do not contain roughness_semantic"
            )
        roughness = np.asarray(
            render_archive["roughness_semantic"],
            dtype=np.float32,
        )
        roughness = np.clip(roughness, 0.0, 1.0)
        arrays.append(("render.roughness", normalized_array(roughness, np)))
        roughness_meta = {
            "source": "Sapiens2 segmentation semantic prior",
            "measured": False,
            "note": (
                "Fallback only; replace with Genesis 9 transferred roughness "
                "when canonical bridge data is available."
            ),
        }
        roughness_source = "sapiens_semantic_prior"

    albedo_meta: dict[str, Any] | None = None
    albedo_source: str | None = None

    if args.albedo_provider == "sapiens":
        if not args.sapiens_albedo:
            raise RuntimeError(
                "Albedo provider is Sapiens2 but no --sapiens-albedo was supplied"
            )
        path = Path(args.sapiens_albedo)
        if not path.is_file():
            raise FileNotFoundError(path)
        arr = normalized_array(np.load(path), np)
        arrays.append(("render.albedo", arr))
        albedo_meta = load_json(args.sapiens_albedo_meta) or {}
        albedo_source = "sapiens2"
    elif args.albedo_provider == "marigold":
        if not args.marigold_albedo:
            raise RuntimeError(
                "Albedo provider is Marigold but no --marigold-albedo was supplied"
            )
        path = Path(args.marigold_albedo)
        if not path.is_file():
            raise FileNotFoundError(path)
        arr = normalized_array(np.load(path), np)
        arrays.append(("render.albedo", arr))
        albedo_meta = load_json(args.marigold_albedo_meta) or {}
        albedo_source = "marigold_v2"

    marigold_meta: dict[str, Any] = {}

    optional = [
        ("depth", args.marigold_depth, args.marigold_depth_meta),
        ("normal", args.marigold_normal, args.marigold_normal_meta),
        ("albedo", None, args.marigold_albedo_meta),
    ]
    for modality, path_value, meta_value in optional:
        if not path_value:
            continue
        path = Path(path_value)
        if not path.is_file():
            raise FileNotFoundError(path)
        arr = normalized_array(np.load(path), np)
        arrays.append((f"marigold.{modality}", arr))
        meta = load_json(meta_value)
        if meta is not None:
            marigold_meta[modality] = meta

    if args.marigold_albedo_meta and args.albedo_provider == "marigold":
        meta = load_json(args.marigold_albedo_meta)
        if meta is not None:
            marigold_meta["albedo"] = meta

    source_image = Path(args.source_image).resolve()

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "asset.sapp"

    chunks = []
    with out_path.open("wb+") as f:
        f.write(b"\0" * HEADER_SIZE)

        for name, arr in arrays:
            aligned = align_up(f.tell())
            if aligned > f.tell():
                f.write(b"\0" * (aligned - f.tell()))

            offset = f.tell()
            raw = arr.tobytes(order="C")
            f.write(raw)
            chunks.append({
                "name": name,
                "dtype": dtype_code(arr.dtype, np),
                "shape": [int(v) for v in arr.shape],
                "offset": int(offset),
                "nbytes": int(len(raw)),
                "alignment": ALIGNMENT,
            })

        manifest_offset = align_up(f.tell())
        if manifest_offset > f.tell():
            f.write(b"\0" * (manifest_offset - f.tell()))

        manifest = {
            "schema": "humanasset.appearance.v1",
            "format_version": FORMAT_VERSION,
            "endianness": "little",
            "units": {
                "length": "meter when provider metadata marks metric=true; see geometry metadata",
                "uv": "normalized_top_left",
            },
            "source": {
                "image_path": str(source_image),
                "image_suffix": source_image.suffix.lower(),
                "sha256": args.source_sha256,
            },
            "geometry_engine": args.geometry_engine,
            "scale": scale_meta,
            "chunks": chunks,
            "surface_metadata": surface_meta,
            "observed_geometry_metadata": observed_geometry_meta,
            "native_geometry": native_geometry,
            "marigold": marigold_meta,
            "render_priors": render_priors_meta,
            "albedo": {
                "provider": albedo_source,
                "chunk": "render.albedo" if albedo_source else None,
                "metadata": albedo_meta,
                "paper_contract": (
                    "Sapiens2 predicts per-pixel diffuse RGB albedo in [0,1]; "
                    "public checkpoint availability is tracked separately."
                ),
            },
            "roughness": {
                "provider": roughness_source,
                "chunk": "render.roughness" if roughness_source else None,
                "metadata": roughness_meta,
                "contract": (
                    "linear Unreal-style roughness scalar in [0,1]; "
                    "Genesis 9 values must be normalized during transfer and "
                    "must not be copied blindly from multi-lobe Iray controls"
                ),
            },
            "render_mode_default": "unlit_source",
            "render_layer_contract": {
                "unlit_source": {
                    "uses": ["source RGB / native ml-sharp color"],
                    "ignores": [
                        "render.sss_mask",
                        "render.specular_ue",
                        "render.albedo",
                        "render.roughness",
                        "marigold.normal",
                    ],
                },
                "lit_skin_optional": {
                    "sss_mask": "render.sss_mask",
                    "specular": "render.specular_ue",
                    "albedo": (
                        "render.albedo when present; provider provenance is stored "
                        "in manifest.albedo"
                    ),
                    "roughness": (
                        "render.roughness when present; provider provenance "
                        "is stored in manifest.roughness"
                    ),
                    "detail_normal": (
                        "marigold.normal when present; never replaces Physics Nphys"
                    ),
                    "note": (
                        "Specular controls dielectric F0/IOR strength; "
                        "Roughness controls highlight width."
                    ),
                },
            },
            "physics_required": False,
            "created_unix": time.time(),
        }

        manifest_bytes = json.dumps(
            manifest,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        f.write(manifest_bytes)
        file_size = f.tell()

        header = HEADER_STRUCT.pack(
            MAGIC,
            FORMAT_VERSION,
            ENDIAN_MARKER,
            int(file_size),
            int(manifest_offset),
            int(len(manifest_bytes)),
            HEADER_SIZE,
            b"\0" * 16,
        )
        f.seek(0)
        f.write(header)

    appearance_sha = file_sha256(out_path)
    pretty = dict(manifest)
    pretty["asset"] = {
        "path": str(out_path),
        "sha256": appearance_sha,
        "file_size": int(file_size),
        "manifest_offset": int(manifest_offset),
        "manifest_size": int(len(manifest_bytes)),
    }
    (out_dir / "appearance_manifest.json").write_text(
        json.dumps(pretty, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(
        "SPHYSICS_EVENT="
        + json.dumps(
            {
                "event": "appearance_pack_complete",
                "time": time.time(),
                "asset": str(out_path),
                "sha256": appearance_sha,
                "chunks": len(chunks),
                "bytes": int(file_size),
            },
            separators=(",", ":"),
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

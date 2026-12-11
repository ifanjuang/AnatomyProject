from __future__ import annotations

import argparse
import hashlib
import json
import struct
import time
from pathlib import Path
from typing import Any

MAGIC = b"SPHYS001"
FORMAT_VERSION = 1
ENDIAN_MARKER = 0x01020304
HEADER_SIZE = 64
ALIGNMENT = 64
HEADER_STRUCT = struct.Struct("<8sIIQQQQ16s")

PHYSICS_ARRAYS = [
    "body_surface","body_soft","body_core","body_core_anchor","body_core_direction",
    "body_core_radius","body_region","body_soft_fraction","body_core_fraction",
    "body_mechanical_structural_attachment","body_mechanical_jaw_attachment",
    "body_mechanical_softness","body_mechanical_sliding",
    "body_mechanical_volume_preservation","body_mechanical_damping",
    "body_mechanical_max_displacement_fraction",
    "body_mass_weight","body_faces","body_edges","body_skin_indices","body_skin_weights",
    "joint_positions","joint_global_rotations","joint_local_rotations",
    "joint_local_rest_offset","joint_bone_length","joint_parent","joint_physics_parent",
    "joint_structural_mask","joint_region","joint_mass_fraction",
    "observed_position","observed_uv","observed_normal_phys","observed_semantic_label",
    "observed_geometry_confidence","observed_priority","observed_kind",
    "observed_body_bind_vertex","observed_body_bind_face","observed_body_bind_barycentric",
    "observed_body_bind_point","observed_body_region","observed_skin_indices",
    "observed_skin_weights","observed_rest_offset",
    "observed_binding_source","observed_correspondence_confidence",
    "observed_mechanical_structural_attachment","observed_mechanical_jaw_attachment",
    "observed_mechanical_softness","observed_mechanical_sliding",
    "observed_mechanical_volume_preservation","observed_mechanical_damping",
    "observed_mechanical_max_displacement_fraction",
]

SURFACE_ARRAYS = [
    "vertices","faces","uv_source_top_left","normal_phys",
    "geometry_confidence","semantic_label","alpha",
]

SURFACE_SEMANTIC_ARRAYS = [
    "semantic_entropy",
]

ALIGNMENT_ARRAYS = [
    "pointmap_intrinsics","source_size_hw","scale","rotation","translation",
]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--physics", required=True)
    p.add_argument("--physics-meta", required=True)
    p.add_argument("--surface", required=True)
    p.add_argument("--surface-meta", required=True)
    p.add_argument("--alignment", required=True)
    p.add_argument("--alignment-meta", required=True)
    p.add_argument("--source-image", required=True)
    p.add_argument("--source-sha256", required=True)
    p.add_argument("--appearance-asset", required=True)
    p.add_argument("--scale-lock", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--no-surface-semantics", action="store_true")
    return p.parse_args()


def align_up(value: int, alignment: int = ALIGNMENT) -> int:
    return (value + alignment - 1) // alignment * alignment


def normalized_array(array, np):
    arr = np.asarray(array)
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif arr.dtype.kind == "f":
        target = np.float16 if arr.dtype.itemsize <= 2 else np.float32
        arr = arr.astype(target, copy=False)
    elif arr.dtype.kind == "i":
        if arr.size:
            lo = int(arr.min())
            hi = int(arr.max())
            if lo < -(2**31) or hi > 2**31 - 1:
                raise OverflowError(f"Integer array cannot be represented as int32: [{lo}, {hi}]")
        arr = arr.astype(np.int32, copy=False)
    elif arr.dtype.kind == "u":
        if arr.dtype.itemsize == 1:
            arr = arr.astype(np.uint8, copy=False)
        else:
            if arr.size and int(arr.max()) > 2**31 - 1:
                raise OverflowError("Unsigned integer array cannot be represented as int32")
            arr = arr.astype(np.int32, copy=False)
    else:
        raise TypeError(f"Unsupported runtime array dtype: {arr.dtype}")

    # The runtime container is always little-endian regardless of host.
    dtype = arr.dtype.newbyteorder("<")
    arr = arr.astype(dtype, copy=False)
    return np.ascontiguousarray(arr)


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


def load_json(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(8 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def collect(prefix: str, archive, names: list[str], np):
    result = []
    for name in names:
        if name not in archive:
            continue
        result.append((f"{prefix}.{name}", normalized_array(archive[name], np)))
    return result


def main() -> int:
    args = parse_args()
    import numpy as np

    physics = np.load(args.physics)
    surface = np.load(args.surface)
    alignment = np.load(args.alignment)
    scale_meta = load_json(args.scale_lock)
    if not bool(scale_meta.get("locked", False)):
        raise RuntimeError("Runtime Physics package requires a locked scale")
    global_scale = float(scale_meta.get("global_scale_factor", 1.0))

    arrays = []
    arrays.extend(collect("physics", physics, PHYSICS_ARRAYS, np))

    for name in SURFACE_ARRAYS:
        if name not in surface:
            continue
        value = surface[name]
        if name == "vertices":
            value = np.asarray(value, dtype=np.float32) * global_scale
        arrays.append((f"surface.{name}", normalized_array(value, np)))
    if not args.no_surface_semantics:
        arrays.extend(collect("surface", surface, SURFACE_SEMANTIC_ARRAYS, np))

    for name in ALIGNMENT_ARRAYS:
        if name not in alignment:
            continue
        value = alignment[name]
        if name in {"scale", "translation"}:
            value = np.asarray(value, dtype=np.float32) * global_scale
        arrays.append((f"alignment.{name}", normalized_array(value, np)))

    if not arrays:
        raise RuntimeError("No arrays selected for runtime package")

    physics_meta = load_json(args.physics_meta)
    surface_meta = load_json(args.surface_meta)
    alignment_meta = load_json(args.alignment_meta)

    source_image = Path(args.source_image).resolve()
    appearance_asset = Path(args.appearance_asset).resolve()
    if not appearance_asset.is_file():
        raise FileNotFoundError(f"Appearance asset not found: {appearance_asset}")
    appearance_sha256 = sha256_file(appearance_asset)
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "asset.sphys"

    chunks = []
    with out_path.open("wb+") as f:
        f.write(b"\0" * HEADER_SIZE)

        for name, arr in arrays:
            target_offset = align_up(f.tell())
            if target_offset > f.tell():
                f.write(b"\0" * (target_offset - f.tell()))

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
            "schema": "sphysics.runtime.v1",
            "format_version": FORMAT_VERSION,
            "endianness": "little",
            "units": {
                "length": "meter",
                "uv": "normalized_top_left",
                "rotation_matrix": "row_major_3x3",
            },
            "source": {
                "image_path": str(source_image),
                "image_suffix": source_image.suffix.lower(),
                "sha256": args.source_sha256,
            },
            "appearance": {
                "path": str(appearance_asset),
                "sha256": appearance_sha256,
                "schema": "humanasset.appearance.v1",
            },
            "scale": scale_meta,
            "chunks": chunks,
            "metadata": {
                "physics": physics_meta,
                "surface": surface_meta,
                "alignment": alignment_meta,
            },
            "runtime_notes": [
                "Scientific/debug caches remain in NPZ; this file is the native runtime transport.",
                "All chunks are uncompressed little-endian C-order arrays aligned to 64-byte file offsets.",
                "Surface normal_phys is the macro contact normal; render-detail normals are separate future appearance data.",
                "Shell observed controllers remain distinguishable from body controllers through physics.observed_kind.",
            ],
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
        if len(header) != HEADER_SIZE:
            raise AssertionError(len(header))
        f.seek(0)
        f.write(header)

    pretty_manifest = dict(manifest)
    pretty_manifest["container"] = {
        "path": str(out_path),
        "file_size": int(file_size),
        "manifest_offset": int(manifest_offset),
        "manifest_size": int(len(manifest_bytes)),
        "header_size": HEADER_SIZE,
    }
    (out_dir / "runtime_manifest.json").write_text(
        json.dumps(pretty_manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(
        "SPHYSICS_EVENT="
        + json.dumps(
            {
                "event": "runtime_pack_complete",
                "time": time.time(),
                "asset": str(out_path),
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

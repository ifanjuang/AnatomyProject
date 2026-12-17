"""Exchange contract for the external FLAME head worker (9F, experimental).

Pure Python, no ML import. The worker itself runs in separate local
environments declared in an untracked config; this module only validates
the job it receives and the manifest it writes back.

Nothing here publishes geometry: every qualification flag must stay false.
"""
from __future__ import annotations

import copy
import math
from pathlib import PurePosixPath

JOB_SCHEMA = "sphysics.head.job.v1"
MANIFEST_SCHEMA = "sphysics.head.manifest.v1"

FLAME_VERTICES = 5023
FLAME_FACES = 9976

QUALIFICATION_FLAGS = (
    "metric_validated",
    "independent_view_validated",
    "geometry_published",
    "F_ready",
)

FOCAL_SOURCES = ("manual", "exif", "estimated")
SHAPE_ENGINES = ("pixel3dmm",)
SKIN_COLOR_MODES = ("base", "photos")
TEXEL_PROVENANCE = ("observed", "inferred", "generated")

# Defaults chosen from the 9F head campaign (see docs/9F_HEAD_WORKER.md).
DEFAULT_OPTIONS = {
    "shape_engine": "pixel3dmm",
    "relief": 1.0,
    "relief_median": False,
    "uv_fill": "freeuv",
    "skin_detail": True,
    "skin_color": "base",
    "viewer": True,
    "turntable_video": False,
    "render_size": 540,
}

REQUIRED_MAPS = ("albedo", "normal", "specular", "roughness", "sss", "provenance")


def _number(value, name, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(value)
    if not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{name} out of range [{lo}, {hi}]")
    return value


def _relative(path, name):
    if not isinstance(path, str) or not path:
        raise ValueError(f"{name} must be a non-empty path")
    path = path.replace("\\", "/")
    p = PurePosixPath(path)
    if p.is_absolute() or ":" in path or ".." in p.parts:
        raise ValueError(f"{name} must be relative to the job folder")
    return p.as_posix()


def _flags(data):
    flags = data.get("flags", {})
    if not isinstance(flags, dict):
        raise ValueError("flags must be an object")
    unknown = set(flags) - set(QUALIFICATION_FLAGS)
    if unknown:
        raise ValueError(f"unknown flags: {sorted(unknown)}")
    if any(flags.get(k, False) is not False for k in QUALIFICATION_FLAGS):
        raise ValueError("qualification flags must stay false")
    return {k: False for k in QUALIFICATION_FLAGS}


def options(overrides=None):
    """Return the full option set: defaults updated by explicit overrides."""
    overrides = {} if overrides is None else overrides
    if not isinstance(overrides, dict):
        raise ValueError("options must be an object")
    unknown = set(overrides) - set(DEFAULT_OPTIONS)
    if unknown:
        raise ValueError(f"unknown options: {sorted(unknown)}")
    out = copy.deepcopy(DEFAULT_OPTIONS)
    out.update(overrides)
    if out["shape_engine"] not in SHAPE_ENGINES:
        raise ValueError("unsupported shape_engine")
    out["relief"] = _number(out["relief"], "relief", 0.0, 2.0)
    if out["skin_color"] not in SKIN_COLOR_MODES:
        raise ValueError("unsupported skin_color")
    if out["uv_fill"] not in ("freeuv", "none"):
        raise ValueError("unsupported uv_fill")
    for key in ("relief_median", "skin_detail", "viewer", "turntable_video"):
        if not isinstance(out[key], bool):
            raise ValueError(f"{key} must be a boolean")
    size = out["render_size"]
    if isinstance(size, bool) or not isinstance(size, int) or not 128 <= size <= 4096:
        raise ValueError("render_size must be an integer in [128, 4096]")
    return out


def validate_job(job):
    """Validate a head job and return it normalized, defaults applied.

    Photos are paths relative to the job folder. Focal length is either
    given (manual / exif, in pixels of the original photo) or left to the
    worker (estimated). The median relief needs at least three photos.
    """
    if not isinstance(job, dict) or job.get("schema") != JOB_SCHEMA:
        raise ValueError(f"schema must be {JOB_SCHEMA}")
    photos = job.get("photos")
    if not isinstance(photos, list) or not 1 <= len(photos) <= 64:
        raise ValueError("photos must be a list of 1 to 64 entries")
    norm = []
    for i, ph in enumerate(photos):
        if not isinstance(ph, dict):
            raise ValueError(f"photos[{i}] must be an object")
        src = ph.get("focal_source", "estimated")
        if src not in FOCAL_SOURCES:
            raise ValueError(f"photos[{i}].focal_source invalid")
        focal = ph.get("focal_px")
        if src == "estimated":
            if focal is not None:
                raise ValueError(f"photos[{i}]: estimated focal must be null")
        else:
            focal = _number(focal, f"photos[{i}].focal_px", 1.0, 1e6)
        norm.append({"path": _relative(ph.get("path"), f"photos[{i}].path"),
                     "focal_px": focal, "focal_source": src})
    if len({p["path"] for p in norm}) != len(norm):
        raise ValueError("duplicate photo paths")
    principal = job.get("principal", 0)
    if isinstance(principal, bool) or not isinstance(principal, int) or not 0 <= principal < len(norm):
        raise ValueError("principal must index photos")
    opts = options(job.get("options"))
    if opts["relief_median"] and len(norm) < 3:
        raise ValueError("relief_median needs at least 3 photos")
    return {"schema": JOB_SCHEMA, "photos": norm, "principal": principal,
            "options": opts, "flags": _flags(job)}


def validate_manifest(manifest):
    """Validate what the worker wrote back; return it with flags forced false."""
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"schema must be {MANIFEST_SCHEMA}")
    mesh = manifest.get("mesh")
    if not isinstance(mesh, dict):
        raise ValueError("mesh must be an object")
    if mesh.get("topology") != "flame2023" or mesh.get("vertices") != FLAME_VERTICES \
            or mesh.get("faces") != FLAME_FACES:
        raise ValueError("mesh must be FLAME topology (5023 vertices, 9976 faces)")
    if mesh.get("pose") != "rest":
        raise ValueError("mesh must be exported in rest pose")
    _relative(mesh.get("path"), "mesh.path")
    maps = manifest.get("maps")
    if not isinstance(maps, dict) or set(REQUIRED_MAPS) - set(maps):
        raise ValueError(f"maps must include {list(REQUIRED_MAPS)}")
    for k, v in maps.items():
        _relative(v, f"maps.{k}")
    prov = manifest.get("texel_provenance", {})
    if not isinstance(prov, dict) or set(prov) != set(TEXEL_PROVENANCE):
        raise ValueError(f"texel_provenance must give {list(TEXEL_PROVENANCE)}")
    total = sum(_number(prov[k], f"texel_provenance.{k}", 0.0, 1.0) for k in TEXEL_PROVENANCE)
    if abs(total - 1.0) > 1e-3:
        raise ValueError("texel_provenance fractions must sum to 1")
    cams = manifest.get("cameras")
    if not isinstance(cams, list) or not cams:
        raise ValueError("cameras must list one entry per used photo")
    for i, c in enumerate(cams):
        if not isinstance(c, dict) or c.get("focal_source") not in FOCAL_SOURCES:
            raise ValueError(f"cameras[{i}] needs a focal_source")
        _number(c.get("focal_px"), f"cameras[{i}].focal_px", 1.0, 1e6)
    out = copy.deepcopy(manifest)
    out["flags"] = _flags(manifest)
    return out

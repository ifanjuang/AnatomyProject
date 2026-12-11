from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import JOB_SCHEMA


class JobError(ValueError):
    pass


@dataclass(frozen=True)
class Job:
    path: Path
    raw: dict[str, Any]

    @property
    def image(self) -> Path:
        return Path(self.raw["image"]).expanduser()

    @property
    def output_dir(self) -> Path:
        return Path(self.raw["output_dir"]).expanduser()

    @property
    def device(self) -> str:
        return str(self.raw.get("device", "cuda:0"))

    @property
    def physics_enabled(self) -> bool:
        physics = self.raw.get("physics")
        if isinstance(physics, dict):
            return bool(physics.get("enabled", False))
        if physics is None:
            return False
        return bool(physics)

    @property
    def appearance(self) -> dict[str, Any]:
        return dict(self.raw.get("appearance") or {})

    @property
    def geometry(self) -> dict[str, Any]:
        return dict(self.raw.get("geometry") or {})

    @property
    def geometry_engine(self) -> str:
        engine = str(self.geometry.get("engine", "sapiens")).strip().lower()
        aliases = {
            "sapiens2": "sapiens",
            "pointmap": "sapiens",
            "sharp": "ml_sharp",
            "ml-sharp": "ml_sharp",
            "mlsharp": "ml_sharp",
        }
        engine = aliases.get(engine, engine)
        if engine not in {"sapiens", "ml_sharp"}:
            raise JobError(f"Unsupported geometry.engine: {engine!r}")
        return engine

    @property
    def depth_pro2(self) -> dict[str, Any]:
        return dict(self.raw.get("depth_pro2") or {})

    @property
    def ml_sharp(self) -> dict[str, Any]:
        return dict(self.raw.get("ml_sharp") or {})

    @property
    def scale(self) -> dict[str, Any]:
        return dict(self.raw.get("scale") or {})

    @property
    def structural_body(self) -> dict[str, Any]:
        return dict(self.raw.get("structural_body") or {})

    @property
    def structural_enabled(self) -> bool:
        return self.physics_enabled or bool(self.structural_body.get("enabled", False))

    @property
    def user_height_m(self) -> float | None:
        value = self.scale.get("user_height_m")
        if value is None:
            return None
        return float(value)

    @property
    def pose_needed(self) -> bool:
        return (
            self.physics_enabled
            or self.structural_enabled
            or self.user_height_m is not None
            or bool(self.scale.get("force_pose", False))
        )

    @property
    def sapiens(self) -> dict[str, Any]:
        return dict(self.raw.get("sapiens") or {})

    @property
    def sam3d_body(self) -> dict[str, Any]:
        return dict(self.raw.get("sam3d_body") or {})

    @property
    def marigold(self) -> dict[str, Any]:
        return dict(self.raw.get("marigold") or {})


def load_job(path: str | Path) -> Job:
    p = Path(path).expanduser().resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("schema") not in (None, JOB_SCHEMA):
        raise JobError(f"Unsupported job schema: {data.get('schema')!r}")
    if not data.get("image"):
        raise JobError("job.image is required")
    if not data.get("output_dir"):
        raise JobError("job.output_dir is required")
    image = Path(data["image"]).expanduser()
    if not image.is_file():
        raise JobError(f"Input image not found: {image}")
    return Job(path=p, raw=data)

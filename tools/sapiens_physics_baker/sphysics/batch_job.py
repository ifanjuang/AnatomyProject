from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp",
}
VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v",
}


class BatchJobError(ValueError):
    pass


@dataclass(frozen=True)
class BatchItem:
    item_id: str
    input_path: Path
    output_dir: Path
    raw_job: dict[str, Any]
    source_kind: str = "image"


@dataclass(frozen=True)
class BatchJob:
    path: Path
    raw: dict[str, Any]
    output_root: Path
    template: dict[str, Any]
    items: tuple[BatchItem, ...]


def _path_id(path: Path) -> str:
    return hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:10]


def _sanitize_component(value: str) -> str:
    value = value.strip().replace(":", "_")
    return "".join(c if c.isalnum() or c in "._- " else "_" for c in value) or "item"


def _iter_images(folder: Path, recursive: bool) -> Iterable[Path]:
    iterator = folder.rglob("*") if recursive else folder.glob("*")
    for path in sorted(iterator):
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            yield path


def _expand_source(source: dict[str, Any]) -> list[tuple[Path, Path, str]]:
    path = Path(source["path"]).expanduser().resolve()
    recursive = bool(source.get("recursive", False))

    if path.is_dir():
        result = []
        for image in _iter_images(path, recursive):
            relative = image.relative_to(path)
            result.append((image, relative.with_suffix(""), "image"))
        return result

    if not path.is_file():
        raise BatchJobError(f"Batch source does not exist: {path}")

    suffix = path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return [(path, Path(_sanitize_component(path.stem)), "image")]
    if suffix in VIDEO_EXTENSIONS:
        return [(path, Path(_sanitize_component(path.stem)), "video")]

    raise BatchJobError(f"Unsupported batch source type: {path}")


def load_batch_job(path: str | Path) -> BatchJob:
    p = Path(path).expanduser().resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("schema") != "humanasset.batch.v1":
        raise BatchJobError(f"Unsupported batch schema: {data.get('schema')!r}")

    output_root_raw = data.get("output_root")
    if not output_root_raw:
        raise BatchJobError("batch.output_root is required")
    output_root = Path(output_root_raw).expanduser().resolve()

    template = copy.deepcopy(data.get("job_template") or {})
    if not template:
        raise BatchJobError("batch.job_template is required")

    sources = list(data.get("sources") or [])
    if not sources:
        raise BatchJobError("batch.sources must contain at least one source")

    used_outputs: set[str] = set()
    items: list[BatchItem] = []

    for source_index, source in enumerate(sources):
        if not isinstance(source, dict) or not source.get("path"):
            raise BatchJobError(f"Invalid source at index {source_index}")

        overrides = copy.deepcopy(source.get("overrides") or {})
        expanded = _expand_source(source)

        for input_path, relative_stem, source_kind in expanded:
            raw_job = copy.deepcopy(template)
            raw_job.update(copy.deepcopy(overrides))

            if source_kind == "video":
                # Video is Appearance-only in the initial architecture.
                physics = dict(raw_job.get("physics") or {})
                physics["enabled"] = False
                raw_job["physics"] = physics

            output_candidate = output_root / relative_stem
            key = str(output_candidate).lower()
            if key in used_outputs:
                output_candidate = output_root / (
                    str(relative_stem) + "_" + _path_id(input_path)
                )
                key = str(output_candidate).lower()
            used_outputs.add(key)

            raw_job["image"] = str(input_path)
            raw_job["output_dir"] = str(output_candidate)

            items.append(BatchItem(
                item_id=f"{len(items):06d}-{_path_id(input_path)}",
                input_path=input_path,
                output_dir=output_candidate,
                raw_job=raw_job,
                source_kind=source_kind,
            ))

    if not items:
        raise BatchJobError("Batch expansion produced no inputs")

    return BatchJob(
        path=p,
        raw=data,
        output_root=output_root,
        template=template,
        items=tuple(items),
    )

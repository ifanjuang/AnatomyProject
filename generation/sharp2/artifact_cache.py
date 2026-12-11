"""Generic immutable artifact cache for expensive external stages.

Cache entries are content-addressed and verified by SHA-256 through pipeline.Cache.
Publication is atomic. Restore never trusts filenames outside the entry directory.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Iterable

from pipeline import Cache, file_digest


def canonical_hash(value) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def source_fingerprint(paths: Iterable[Path]) -> list[tuple[str, str]]:
    out = []
    for p in paths:
        p = Path(p)
        if not p.is_file():
            raise FileNotFoundError(p)
        out.append((p.name, file_digest(p)))
    return out


def stage_key(cache: Cache, stage: str, *, config: dict, parents: list, version: str) -> str:
    if not version:
        raise ValueError("explicit stage version/fingerprint required")
    return cache.key(stage, config, parents, version)


def restore_entry(cache: Cache, key: str, output_dir: Path) -> dict | None:
    if not cache.valid(key):
        return None
    src = cache.root / key
    try:
        manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        return None
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    restored = []
    for item in artifacts:
        if not isinstance(item, dict):
            return None
        stored = item.get("stored_name")
        original = item.get("original_name")
        if not isinstance(stored, str) or Path(stored).name != stored:
            return None
        if not isinstance(original, str) or Path(original).name != original:
            return None
        source = src / stored
        if not source.is_file():
            return None
        dest = output_dir / original
        if dest.exists():
            stem, suffix = dest.stem, dest.suffix
            i = 1
            while dest.exists():
                dest = output_dir / f"{stem}-{i}{suffix}"
                i += 1
        fd, tmp = tempfile.mkstemp(dir=output_dir)
        os.close(fd)
        try:
            shutil.copyfile(source, tmp)
            if file_digest(tmp) != item.get("sha256"):
                return None
            os.replace(tmp, dest)
        finally:
            Path(tmp).unlink(missing_ok=True)
        restored.append(dict(item, local_path=str(dest)))
    return dict(manifest, artifacts=restored, cache_hit=True, cache_key=key)


def publish_entry(cache: Cache, key: str, *, artifacts: list[dict], metadata: dict) -> None:
    if cache.valid(key):
        return
    cache.root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache.root) as td:
        staging = Cache(td)
        entry = staging.root / key
        entry.mkdir()
        rows = []
        names = []
        for i, item in enumerate(artifacts):
            p = Path(item["local_path"])
            if not p.is_file():
                raise FileNotFoundError(p)
            stored = f"artifact-{i:04d}{p.suffix.lower()}"
            shutil.copyfile(p, entry / stored)
            names.append(stored)
            rows.append({
                "stored_name": stored,
                "original_name": p.name,
                "sha256": file_digest(entry / stored),
                "kind": item.get("kind"),
                "node_id": item.get("node_id"),
            })
        manifest = {"artifacts": rows, "metadata": metadata}
        (entry / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        names.append("manifest.json")
        staging.commit(key, names)
        target = cache.root / key
        for _ in range(3):
            if cache.valid(key):
                return
            if target.exists():
                quarantine = cache.root / (".corrupt-" + uuid.uuid4().hex)
                try:
                    target.rename(quarantine)
                except FileNotFoundError:
                    continue
            try:
                entry.rename(target)
                return
            except OSError:
                if cache.valid(key):
                    return
        raise OSError("artifact cache publication contention")

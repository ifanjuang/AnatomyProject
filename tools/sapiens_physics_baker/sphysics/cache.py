from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def sha256_file(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def lightweight_path_fingerprint(value: str | os.PathLike[str] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    p = Path(value)
    try:
        st = p.stat()
    except OSError:
        return {"path": str(p)}
    result: dict[str, Any] = {
        "path": str(p.resolve()),
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
    }
    # Config/text files are cheap to hash. Avoid hashing multi-GB checkpoints every run.
    if p.is_file() and st.st_size <= 16 * 1024 * 1024:
        result["sha256"] = sha256_file(p)
    return result


def cache_key(source_sha256: str, task_name: str, signature: dict[str, Any]) -> str:
    payload = {
        "source_sha256": source_sha256,
        "task": task_name,
        "signature": signature,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def marker_valid(marker_path: Path, expected_outputs: list[str]) -> bool:
    if not marker_path.is_file():
        return False
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if marker.get("status") != "complete":
        return False
    root = marker_path.parent
    return all((root / rel).is_file() for rel in expected_outputs)

"""Small append-only execution graph report for Sharp2 stages."""
from __future__ import annotations
import json, os, tempfile, time
from pathlib import Path


class RuntimeGraph:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.nodes = data.get("nodes", []) if isinstance(data, dict) else []
        else:
            self.nodes = []

    def add(self, *, stage: str, key: str, parents: list[str], status: str, metrics: dict | None = None, outputs: list[str] | None = None):
        row = {
            "stage": stage,
            "key": key,
            "parents": list(parents),
            "status": status,
            "metrics": metrics or {},
            "outputs": outputs or [],
            "timestamp_unix": time.time(),
        }
        self.nodes.append(row)
        self._write()
        return row

    def _write(self):
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        os.close(fd)
        try:
            Path(tmp).write_text(json.dumps({"nodes": self.nodes}, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)

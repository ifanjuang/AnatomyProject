"""Client for a persistent local VGGT-Omega worker."""
from __future__ import annotations
import json, urllib.error, urllib.request
from pathlib import Path


class VGGTOmegaError(RuntimeError):
    pass


class VGGTOmegaProvider:
    def __init__(self, base_url="http://127.0.0.1:8790", timeout=600.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)

    def _json(self, method, path, payload=None):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=body,
                                     headers={"Content-Type":"application/json"} if body else {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
        except (OSError, urllib.error.HTTPError) as e:
            raise VGGTOmegaError(f"VGGT-Omega worker request failed: {e}") from e
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except Exception as e:
            raise VGGTOmegaError("VGGT-Omega worker returned invalid JSON") from e

    def health(self):
        return self._json("GET", "/health")

    def offload(self): return self._json('POST','/offload',{})
    def load(self): return self._json('POST','/load',{})

    def infer(self, images: list[Path], output_dir: Path, *, image_resolution=512, mode="balanced"):
        if not images:
            raise ValueError("at least one image is required")
        output_dir = Path(output_dir).resolve(); output_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "images": [str(Path(p).resolve()) for p in images],
            "output_dir": str(output_dir),
            "image_resolution": int(image_resolution),
            "mode": str(mode),
        }
        return self._json("POST", "/infer", payload)

from __future__ import annotations

import copy
import hashlib
import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

from generator_provider import GeneratedArtifact, GenerationResult


class ComfyError(RuntimeError):
    pass


def _json_value(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def load_json(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ComfyError(f"JSON object required: {path}")
    return data


def validate_api_workflow(workflow: dict[str, Any]) -> None:
    if not workflow:
        raise ComfyError("workflow is empty")
    bad = []
    for node_id, node in workflow.items():
        if not isinstance(node, dict) or "class_type" not in node or not isinstance(node.get("inputs"), dict):
            bad.append(str(node_id))
    if bad:
        raise ComfyError(
            "ComfyUI API-format workflow required (node objects with class_type and inputs); "
            f"invalid nodes: {', '.join(bad[:8])}"
        )


def apply_bindings(workflow: dict[str, Any], spec: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """Patch a Comfy API workflow without embedding workflow-specific node IDs in Sharp2.

    Binding format:
      {"seed": {"node": "12", "input": "seed"}, ...}
    A binding may include an optional literal transform: {"prefix": "...", "suffix": "..."}.
    """
    validate_api_workflow(workflow)
    patched = copy.deepcopy(workflow)
    for key, value in values.items():
        if key not in spec:
            continue
        bind = spec[key]
        if not isinstance(bind, dict):
            raise ComfyError(f"binding {key!r} must be an object")
        node_id = str(bind.get("node", ""))
        input_name = bind.get("input")
        if node_id not in patched:
            raise ComfyError(f"binding {key!r}: node {node_id!r} not found")
        if not isinstance(input_name, str) or not input_name:
            raise ComfyError(f"binding {key!r}: input name is required")
        if input_name not in patched[node_id]["inputs"] and not bool(bind.get("allow_new", False)):
            raise ComfyError(f"binding {key!r}: input {input_name!r} not found on node {node_id}")
        if "prefix" in bind or "suffix" in bind:
            value = f"{bind.get('prefix','')}{value}{bind.get('suffix','')}"
        patched[node_id]["inputs"][input_name] = value
    return patched


def collect_artifacts(history_entry: dict[str, Any]) -> list[GeneratedArtifact]:
    out: list[GeneratedArtifact] = []
    outputs = history_entry.get("outputs") or {}
    if not isinstance(outputs, dict):
        return out
    seen: set[tuple[str, str, str]] = set()
    for node_id, payload in outputs.items():
        stack = [payload]
        while stack:
            obj = stack.pop()
            if isinstance(obj, dict):
                if isinstance(obj.get("filename"), str):
                    key = (obj["filename"], str(obj.get("subfolder", "")), str(obj.get("type", "output")))
                    if key not in seen:
                        seen.add(key)
                        out.append(GeneratedArtifact(
                            filename=key[0], subfolder=key[1], kind=key[2], node_id=str(node_id)
                        ))
                stack.extend(obj.values())
            elif isinstance(obj, list):
                stack.extend(obj)
    return out


class HttpTransport:
    def request_json(self, method: str, url: str, payload: Any | None = None, timeout: float = 30.0) -> Any:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            raise ComfyError(f"ComfyUI HTTP {e.code} {url}: {raw[:4000]}") from e
        except OSError as e:
            raise ComfyError(f"ComfyUI request failed {url}: {e}") from e
        return json.loads(raw.decode("utf-8")) if raw else {}

    def upload_image(self, base_url: str, path: Path, timeout: float = 60.0, remote_name: str | None = None) -> dict[str, Any]:
        boundary = "----Sharp2" + uuid.uuid4().hex
        filename = remote_name or path.name
        ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        data = path.read_bytes()
        chunks = [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="image"; filename="{filename}"\r\n'.encode(),
            f"Content-Type: {ctype}\r\n\r\n".encode(), data, b"\r\n",
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="type"\r\n\r\ninput\r\n',
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n',
            f"--{boundary}--\r\n".encode(),
        ]
        req = urllib.request.Request(
            base_url.rstrip("/") + "/upload/image",
            data=b"".join(chunks),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise ComfyError(f"ComfyUI upload HTTP {e.code}: {e.read().decode('utf-8','replace')[:4000]}") from e
        except OSError as e:
            raise ComfyError(f"ComfyUI upload failed: {e}") from e

    def download(self, url: str, destination: Path, timeout: float = 120.0) -> None:
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                destination.write_bytes(r.read())
        except OSError as e:
            raise ComfyError(f"ComfyUI download failed {url}: {e}") from e


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _remote_upload_name(key: str, path: Path) -> str:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in path.name)
    role = "".join(c if c.isalnum() or c in "-_" else "_" for c in key)[:32] or "image"
    return f"sharp2_{role}_{_file_sha256(path)[:12]}_{safe}"


class ComfyProvider:
    name = "comfy"

    def __init__(self, base_url: str = "http://127.0.0.1:8188", *, poll_interval: float = 0.5,
                 timeout: float = 3600.0, transport: HttpTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.base_url = base_url.rstrip("/")
        self.poll_interval = max(0.01, float(poll_interval))
        self.timeout = float(timeout)
        self.transport = transport or HttpTransport()
        self.sleep = sleep

    def health(self) -> dict[str, Any]:
        return self.transport.request_json("GET", self.base_url + "/system_stats", timeout=10.0)

    def generate(self, *, workflow: dict[str, Any], bindings: dict[str, Any], values: dict[str, Any],
                 output_dir: Path, input_image: Path | None = None,
                 input_images: dict[str, Path] | None = None) -> GenerationResult:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        vals = dict(values)
        uploads: dict[str, Any] = {}

        # Backwards-compatible single image binding. Multiple named images are supported
        # for reference/control workflows without embedding node IDs in Sharp2.
        images: dict[str, Path] = {}
        if input_image is not None:
            images["input_image"] = Path(input_image)
        for key, path in (input_images or {}).items():
            if not isinstance(key, str) or not key:
                raise ComfyError("input image binding names must be non-empty strings")
            images[key] = Path(path)

        for key, path in images.items():
            if not path.is_file():
                raise ComfyError(f"input image not found for {key}: {path}")
            requested_name = _remote_upload_name(key, path)
            try:
                meta = self.transport.upload_image(self.base_url, path, remote_name=requested_name)
            except TypeError:
                # Backwards compatibility for custom transports implementing the Dev10.1 API.
                meta = self.transport.upload_image(self.base_url, path)
            remote_name = meta.get("name") or requested_name
            subfolder = meta.get("subfolder") or ""
            vals[key] = f"{subfolder}/{remote_name}".replace("\\", "/") if subfolder else remote_name
            uploads[key] = meta

        prompt = apply_bindings(workflow, bindings, vals)
        client_id = str(uuid.uuid4())
        queued = self.transport.request_json(
            "POST", self.base_url + "/prompt", {"prompt": prompt, "client_id": client_id}, timeout=30.0
        )
        prompt_id = queued.get("prompt_id") if isinstance(queued, dict) else None
        if not prompt_id:
            raise ComfyError(f"ComfyUI did not return prompt_id: {queued!r}")

        deadline = time.monotonic() + self.timeout
        entry = None
        while time.monotonic() < deadline:
            hist = self.transport.request_json("GET", self.base_url + "/history/" + urllib.parse.quote(str(prompt_id)), timeout=30.0)
            if isinstance(hist, dict) and str(prompt_id) in hist:
                candidate = hist[str(prompt_id)]
                status = candidate.get("status") or {}
                if status.get("completed") is True or status.get("status_str") in {"success", "error"}:
                    entry = candidate
                    break
            self.sleep(self.poll_interval)
        if entry is None:
            raise ComfyError(f"ComfyUI prompt timed out: {prompt_id}")
        status = entry.get("status") or {}
        if status.get("status_str") == "error":
            raise ComfyError(f"ComfyUI execution failed: {status!r}")

        artifacts = collect_artifacts(entry)
        local_artifacts: list[GeneratedArtifact] = []
        for i, art in enumerate(artifacts):
            safe_name = Path(art.filename).name
            dest = output_dir / safe_name
            if dest.exists():
                dest = output_dir / f"{i:03d}-{safe_name}"
            query = urllib.parse.urlencode({"filename": art.filename, "subfolder": art.subfolder, "type": art.kind})
            self.transport.download(self.base_url + "/view?" + query, dest, timeout=300.0)
            local_artifacts.append(GeneratedArtifact(
                filename=art.filename, subfolder=art.subfolder, kind=art.kind,
                node_id=art.node_id, local_path=dest,
            ))

        report = {
            "provider": self.name,
            "base_url": self.base_url,
            "prompt_id": str(prompt_id),
            "client_id": client_id,
            "upload": uploads.get("input_image"),
            "uploads": uploads,
            "values": vals,
            "artifacts": [
                {"filename": a.filename, "subfolder": a.subfolder, "type": a.kind,
                 "node_id": a.node_id, "local_path": str(a.local_path) if a.local_path else None}
                for a in local_artifacts
            ],
            "status": status,
        }
        (output_dir / "generator-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return GenerationResult(provider=self.name, job_id=str(prompt_id), artifacts=local_artifacts, metadata=report)

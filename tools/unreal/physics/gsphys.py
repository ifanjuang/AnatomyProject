"""Portable physics cache manifest. No renderer or AI dependency."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

VERSION = 1
REQUIRED = ("skeleton", "material_field", "graph", "bindings")

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def validate(source, manifest):
    source, manifest = Path(source), Path(manifest)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if data.get("version") != VERSION or data.get("source_sha256") != digest(source):
        raise ValueError("Cache version or source mismatch")
    if data.get("units") != "meters" or data.get("frame") != "source_local":
        raise ValueError("Unsupported coordinate convention")
    if type(data.get("gaussian_count")) is not int or data["gaussian_count"] <= 0:
        raise ValueError("Invalid Gaussian count")
    for key in REQUIRED:
        block = data["blocks"][key]
        name = block["file"]
        if not isinstance(name, str) or Path(name).name != name or name in (".", ".."):
            raise ValueError("Invalid block path")
        p = manifest.parent / name
        if p.resolve().parent != manifest.parent.resolve():
            raise ValueError("Block escapes cache directory")
        if p.stat().st_size != block["bytes"] or digest(p) != block["sha256"]:
            raise ValueError("Corrupt block: " + key)
    return data

def publish(source, manifest, count, blocks):
    source, manifest = Path(source), Path(manifest)
    if type(count) is not int or count <= 0:
        raise ValueError("Invalid count")
    data = dict(version=VERSION, source_sha256=digest(source),
                gaussian_count=count, units="meters", frame="source_local", blocks={})
    for key in REQUIRED:
        p = Path(blocks[key]).resolve()
        if p.parent != manifest.parent.resolve():
            raise ValueError("Blocks must reside beside manifest")
        data["blocks"][key] = dict(file=p.name, bytes=p.stat().st_size, sha256=digest(p))
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=manifest.parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    try:
        validate(source, tmp)
        os.replace(tmp, manifest)
    finally:
        tmp.unlink(missing_ok=True)
    return data

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate a GS physics cache manifest")
    parser.add_argument("source", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    validate(args.source, args.manifest)
    print("Manifest integrity verified; semantic validation is separate.")

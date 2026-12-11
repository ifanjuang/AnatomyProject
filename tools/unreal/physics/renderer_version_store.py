"""Local immutable renderer build registry; no download or automatic execution.

Register an externally prepared packaged Win64 build, identify it by exact
provenance and file hashes, then switch the active selection explicitly.
Never replace/delete a running installation. Registry is a per-user local
file, not a publisher signature or a native qualification report.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

SCHEMA = 1
MAX_REGISTRY = 1024 * 1024
MAX_FILES = 20000
MAX_FILE_BYTES = 16 * 1024**3
HEX = re.compile(r"[0-9a-f]{40}\Z")
IDENT = re.compile(r"[a-z0-9][a-z0-9_.-]{0,95}\Z")
FEATURES = {"async_ply", "gpu_static_cache", "gpu_prewarm", "binding_mapping", "radix_bridge", "prepared_disk_cache"}
RENDERERS = {"guwinston", "opensplat4d", "nanogs", "epic"}


def _id(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise ValueError("Invalid build identifier")
    return value


def _sha(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("Expected full lowercase Git commit SHA")
    return value


def _digest(path):
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("File exceeds registry hashing bound: " + str(path))
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Build directory required")
    result = {}
    seen = set()
    for folder, dirs, files in os.walk(root, followlinks=False):
        for name in sorted(dirs + files):
            path = Path(folder) / name
            if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
                raise ValueError("Build may not contain links or junctions")
        for name in sorted(files):
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            if rel.casefold() in seen or not path.is_file():
                raise ValueError("Ambiguous or unsupported build entry")
            seen.add(rel.casefold())
            if len(seen) > MAX_FILES:
                raise ValueError("Too many build files")
            result[rel] = _digest(path)
    return dict(sorted(result.items()))


def read_registry(path):
    path = Path(path)
    if not path.exists():
        return {"schema": SCHEMA, "active": None, "previous": None, "builds": {}}
    with path.open("rb") as stream:
        raw = stream.read(MAX_REGISTRY + 1)
    if len(raw) > MAX_REGISTRY:
        raise ValueError("Registry exceeds size bound")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("builds"), dict):
        raise ValueError("Unsupported registry")
    if len(data["builds"]) > 64:
        raise ValueError("Too many registered builds")
    for key in ("active", "previous"):
        value = data.get(key)
        if value is not None and value not in data["builds"]:
            raise ValueError("Dangling registry pointer")
    return data


def write_registry(path, data):
    path = Path(path)
    raw = json.dumps(data, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
    if len(raw) > MAX_REGISTRY:
        raise ValueError("Registry exceeds size bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".renderer-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def register(data, build_id, root, executable, *, renderer, upstream, viewer, engine, features=()):
    build_id = _id(build_id)
    if build_id in data["builds"] or len(data["builds"]) >= 64:
        raise ValueError("Build already registered or registry full")
    if renderer not in RENDERERS or not isinstance(engine, str) or not engine.strip() or len(engine) > 80:
        raise ValueError("Invalid renderer or engine label")
    upstream, viewer = _sha(upstream), _sha(viewer)
    features = sorted(set(features))
    if not set(features) <= FEATURES:
        raise ValueError("Unknown feature")
    if "prepared_disk_cache" in features and "async_ply" not in features:
        raise ValueError("Prepared disk cache requires async preparation")
    if "gpu_static_cache" in features and "async_ply" not in features:
        raise ValueError("Static cache requires async preparation")
    if "gpu_prewarm" in features and "gpu_static_cache" not in features:
        raise ValueError("Prewarm requires static cache")
    root = Path(root).resolve(strict=True)
    exe = (root / executable).resolve(strict=True)
    if not exe.is_relative_to(root) or exe.suffix.lower() != ".exe" or not exe.is_file():
        raise ValueError("Executable must be inside the registered build")
    for entry in data["builds"].values():
        existing = Path(entry["root"])
        if root == existing or root.is_relative_to(existing) or existing.is_relative_to(root):
            raise ValueError("Build directories must be disjoint")
    files = inventory(root)
    rel = exe.relative_to(root).as_posix()
    if rel not in files:
        raise ValueError("Executable missing from inventory")
    data["builds"][build_id] = {
        "root": str(root), "executable": rel, "renderer": renderer,
        "upstream_commit": upstream, "viewer_commit": viewer, "engine": engine,
        "declared_features": features, "files": files,
        "qualification": "unverified",
    }
    return data["builds"][build_id]


def verify(data, build_id):
    entry = data["builds"][_id(build_id)]
    root = Path(entry["root"])
    exe = root / entry["executable"]
    if not exe.resolve(strict=True).is_relative_to(root.resolve(strict=True)):
        raise ValueError("Executable escaped registered directory")
    if inventory(root) != entry["files"]:
        raise ValueError("Build files changed; register a new isolated build")
    return exe


def activate(data, build_id):
    exe = verify(data, build_id)
    if data["active"] != build_id:
        data["previous"] = data["active"]
        data["active"] = build_id
    return exe


def rollback(data):
    previous = data["previous"]
    if previous is None:
        raise ValueError("No previous build")
    return activate(data, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    reg = sub.add_parser("register")
    reg.add_argument("id")
    reg.add_argument("root")
    reg.add_argument("executable", help="Path relative to build root")
    reg.add_argument("--renderer", required=True, choices=sorted(RENDERERS))
    reg.add_argument("--upstream", required=True)
    reg.add_argument("--viewer", required=True)
    reg.add_argument("--engine", required=True)
    reg.add_argument("--feature", action="append", default=[], choices=sorted(FEATURES))
    for name in ("verify", "activate"):
        sub.add_parser(name).add_argument("id")
    sub.add_parser("rollback")
    sub.add_parser("list")
    args = parser.parse_args()
    # Serialize writers using a fail-closed exclusive lock. A crashed writer
    # leaves a lock requiring explicit operator inspection, never auto-break.
    args.registry.parent.mkdir(parents=True, exist_ok=True)
    lock = args.registry.with_name(args.registry.name + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.close(fd)
        data = read_registry(args.registry)
        if args.command == "register":
            register(data, args.id, args.root, args.executable, renderer=args.renderer,
                     upstream=args.upstream, viewer=args.viewer, engine=args.engine,
                     features=args.feature)
            write_registry(args.registry, data)
        elif args.command == "activate":
            exe = activate(data, args.id)
            write_registry(args.registry, data)
            print(exe)
        elif args.command == "rollback":
            exe = rollback(data)
            write_registry(args.registry, data)
            print(exe)
        elif args.command == "verify":
            print(verify(data, args.id))
        else:
            print(json.dumps({k: v for k, v in data.items() if k != "builds"} |
                             {"builds": {k: {a: b for a, b in v.items() if a != "files"}
                                         for k, v in data["builds"].items()}}, indent=2))
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()

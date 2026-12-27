"""Read-only local asset integrity audit. No downloads or qualification."""
import argparse
import hashlib
import json
from pathlib import Path, PureWindowsPath

def audit(root, manifest):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("root must be a directory")
    if manifest.get("schema") != "anatomy.local_assets/1":
        raise ValueError("unsupported schema")
    entries = manifest["files"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("nonempty files list required")
    results = []
    seen = set()
    for entry in entries:
        rel = entry["path"]
        p = Path(rel)
        w = PureWindowsPath(rel)
        if not rel or p.is_absolute() or w.drive or w.root or ".." in w.parts or ".." in p.parts:
            raise ValueError("unsafe relative path")
        target = (root / p).resolve()
        if not target.is_relative_to(root) or target == root:
            raise ValueError("path escapes root")
        key = str(target).casefold()
        if key in seen:
            raise ValueError("duplicate path")
        seen.add(key)
        expected = entry.get("sha256")
        if expected is not None and (not isinstance(expected, str) or len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected)):
            raise ValueError("invalid sha256")
        row = {"path": rel, "status": "missing"}
        if target.is_file():
            h = hashlib.sha256()
            with target.open("rb") as f:
                before = target.stat()
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(block)
                after = target.stat()
            digest = h.hexdigest()
            row.update(sha256=digest, size=after.st_size)
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                row["status"] = "changed_during_read"
            elif expected is None:
                row["status"] = "present_unpinned"
            else:
                row["status"] = "integrity_ok" if digest == expected else "hash_mismatch"
        results.append(row)
    return {"schema": "anatomy.local_asset_audit/1", "files": results}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    report = audit(args.root, json.loads(Path(args.manifest).read_text(encoding="utf-8")))
    print(json.dumps(report, indent=2))
    return 0 if all(r["status"] == "integrity_ok" for r in report["files"]) else 1

if __name__ == "__main__":
    raise SystemExit(main())

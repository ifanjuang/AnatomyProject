"""Import the complete 9E source snapshot and pinned Unreal subtree into a fresh clone."""
import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/ifanjuang/Splatviewer_VR.git"
UE_REV = "0c5479143dcc81beed40a02626e92ac47b7486a4"
SHARP_ZIP_SHA = "e10846afe8d010da2bda695c574220189d44121199a9900621bd13f9b4251c58"
PROVENANCE = "dependencies/sharp2-import-provenance.json"
UE_PATHS = ("projects/Splatviewer_UE", "tools/unreal", "tools/sapiens_physics_baker", "tests/fixtures",
            ".github/workflows/gs-physics-cpu.yml", ".github/workflows/sphysics-check.yml")
UE_DOCS = ("LICENSE.md", "README.md", "RELEASE_NOTES.md", "docs/DEVELOPMENT_ROADMAP.md",
           "docs/RENDERER_INTEGRATION.md", "docs/XR_HANDS.md", "docs/render-pipeline-integration.md")
def git(cwd, *args):
    return subprocess.check_output(["git", "-C", str(cwd), *args], stderr=None)
def digest(b):
    return hashlib.sha256(b).hexdigest()
def blobsha(b):
    return hashlib.sha1(("blob %d" % len(b)).encode() + b"\0" + b).hexdigest()
def read_git_blobs(cwd, entries):
    # Git archives/checkouts may apply EOL or export-subst transformations.
    # Read the stored bytes from the object database, not a worktree or archive.
    request = "".join(sha + "\n" for _, sha in entries.values()).encode("ascii")
    raw = subprocess.check_output(["git", "-C", str(cwd), "cat-file", "--batch"], input=request)
    stream = BytesIO(raw)
    out = {}
    for name, (_, sha) in entries.items():
        header = stream.readline().split()
        if len(header) != 3 or header[0] != sha.encode("ascii") or header[1] != b"blob":
            raise ValueError("Invalid Git blob header: " + name)
        size = int(header[2])
        if size < 0:
            raise ValueError("Invalid Git blob size: " + name)
        data = stream.read(size)
        if len(data) != size or stream.read(1) != b"\n" or blobsha(data) != sha:
            raise ValueError("UE source hash mismatch: " + name)
        out[name] = data
    if stream.read(1):
        raise ValueError("Unexpected trailing Git blob output")
    return out
def safe(name):
    p = PurePosixPath(name)
    if p.is_absolute() or any(x in ("..", ".", "") for x in p.parts) or "\\" in name or ":" in name or ".git" in p.parts:
        raise ValueError("Unsafe member: " + name)
    return p
def read_zip(path):
    out = {}
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("CRC failed")
        for i in z.infolist():
            if i.is_dir():
                continue
            safe(i.filename)
            if stat.S_ISLNK(i.external_attr >> 16) or i.filename in out:
                raise ValueError("Unsafe duplicate/link: " + i.filename)
            out[i.filename] = z.read(i)
    return out
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sharp2-archive", required=True, type=Path)
    p.add_argument("--commit", action="store_true")
    a = p.parse_args()
    if git(ROOT, "status", "--porcelain", "--untracked-files=all").strip():
        raise SystemExit("Use a clean new clone; do not overwrite local work.")
    if git(ROOT, "branch", "--show-current").decode().strip() != "main":
        raise SystemExit("Use the main branch in a fresh AnatomyProject clone.")
    for d in ("generation/sharp2", "projects/Splatviewer_UE", "tools/unreal", "tools/sapiens_physics_baker", "tests/fixtures", "docs/upstream/splatviewer"):
        if (ROOT / d).exists():
            raise SystemExit("Destination already exists: " + d)
    archive = a.sharp2_archive.resolve(strict=True)
    if digest(archive.read_bytes()) != SHARP_ZIP_SHA:
        raise ValueError("Unexpected Sharp2 archive SHA-256")
    sharp = read_zip(archive)
    m = json.loads(sharp[PROVENANCE])
    expected = m["files_sha256"]
    if m["file_count"] != 730 or set(sharp) != set(expected) | {PROVENANCE}:
        raise ValueError("Source manifest mismatch")
    for n, h in expected.items():
        if not n.startswith("generation/sharp2/") or digest(sharp[n]) != h:
            raise ValueError("Source digest mismatch: " + n)
    modes = {n: "100644" for n in sharp}
    combined = dict(sharp)
    with tempfile.TemporaryDirectory(prefix="anatomy-ue-import-") as tmp:
        tmp = Path(tmp)
        upstream = tmp / "upstream"
        upstream.mkdir()
        git(upstream, "init", "--quiet")
        git(upstream, "fetch", "--depth=1", REPO, UE_REV)
        if git(upstream, "rev-parse", "FETCH_HEAD").decode().strip() != UE_REV:
            raise ValueError("UE revision mismatch")
        paths = UE_PATHS + UE_DOCS
        entries = {}
        for record in git(upstream, "ls-tree", "-r", "-z", UE_REV, "--", *paths).split(b"\0"):
            if not record:
                continue
            meta, name = record.split(b"\t", 1)
            mode, kind, sha = meta.decode().split()
            n = name.decode("utf-8")
            safe(n)
            if kind != "blob" or mode not in ("100644", "100755"):
                raise ValueError("Unsupported tree entry: " + n)
            entries[n] = (mode, sha)
        ue = read_git_blobs(upstream, entries)
        for n,b in ue.items():
            mode, sha = entries[n]
            if blobsha(b) != sha:
                raise ValueError("UE source hash mismatch: " + n)
            target = "docs/upstream/splatviewer/" + n if n in UE_DOCS else n
            if target in combined:
                raise ValueError("Collision: " + target)
            combined[target] = b
            modes[target] = mode
    for n in combined:
        dest = ROOT / safe(n)
        if dest.exists() or dest.is_symlink() or any(parent.is_symlink() for parent in dest.parents):
            raise ValueError("Destination collision: " + n)
    # All downloads and validations happen before writes.
    written = []
    try:
        for n,b in combined.items():
            dest = ROOT / n
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(b)
            written.append(n)
        manifest_path = ROOT / "dependencies/imported-components.json"
        if manifest_path.exists():
            raise FileExistsError(manifest_path)
        manifest = {"schema_version": 1, "sharp2_files": len(expected), "unreal_revision": UE_REV,
                    "unreal_files": len(entries), "imported_files_sha256": {n: digest(b) for n,b in combined.items()},
                    "metric_validated": False, "F_ready": False, "native_ue_validated": False}
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        written.append("dependencies/imported-components.json")
        # Update existing documentation and manifest explicitly; no blanket git add.
        replacements = {
            "README.md": [("consolidation 9E expérimentale, import complet des composants à terminer", "consolidation 9E expérimentale, sources importées"),
                          ("les sources complètes sont préparées séparément pour un import contrôlé", "les sources Sharp2 et UE sont réunies dans cet arbre")],
            "dependencies/sources.json": [("prepared_source_archive_not_yet_imported", "imported"), ("pinned_source_not_yet_imported", "imported")],
            "CHANGELOG.md": [("Import des sources dans main et tag de release à effectuer après vérification", "Sources importées et contrôlées par empreinte ; tag de release à créer après qualification")],
        }
        for n, pairs in replacements.items():
            path = ROOT / n
            text = path.read_text(encoding="utf-8")
            for old,new in pairs:
                if old not in text:
                    raise ValueError("Expected documentation anchor missing: " + n)
                text = text.replace(old,new,1)
            path.write_text(text,encoding="utf-8")
        for i in range(0,len(written),60):
            git(ROOT, "-c", "core.autocrlf=false", "add", "-f", "--", *written[i:i+60])
        git(ROOT, "add", "--", *replacements)
        for n, mode in modes.items():
            if mode == "100755":
                git(ROOT,"update-index","--chmod=+x","--",n)
        index = {}
        for record in git(ROOT,"ls-files","-s","-z").split(b"\0"):
            if record:
                meta,name=record.split(b"\t",1)
                mode,sha,stage=meta.decode().split()
                index[name.decode("utf-8")]=(mode,sha,stage)
        for n,b in combined.items():
            if index.get(n)!=(modes[n],blobsha(b),"0"):
                raise ValueError("Staged source mismatch: "+n)
        print("Verified",len(expected),"Sharp2 files and",len(entries),"UE/preparation files.")
        if a.commit:
            git(ROOT,"commit","-m","Consolidate Sharp2 9E, Human Asset Baker and Unreal sources")
            print("Local commit:",git(ROOT,"rev-parse","HEAD").decode().strip())
        else:
            print("Sources staged. Inspect git diff --cached --stat before committing.")
    except Exception:
        print("Import stopped. Inspect this fresh clone; no remote push occurred. Do not force overwrite or rerun over partial files.")
        raise
if __name__ == "__main__":
    main()

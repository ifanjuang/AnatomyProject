"""Minimal Splatviewer UE folder contract v1; standard library only.

Point at the final PLY folder, not a reconstruction job directory. This is
metadata discovery, NOT geometric, temporal, appearance or physics validation.
"""
from dataclasses import dataclass
from functools import cmp_to_key
import json
import math
from pathlib import Path
import os
import tempfile

MAX_MANIFEST_BYTES=65536
MAX_FRAMES=100000
MAX_FPS=240
MIN_SCALE=1e-6
MAX_SCALE=1e6


def ascii_lower(s):
    return s.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"))


def natural_compare(a,b):
    # Compare ASCII digit runs without integer conversion; equal numeric runs
    # are resolved by the original full name in UTF-16 code-unit order (Win64).
    x=ascii_lower(a).encode("utf-16-be","surrogatepass")
    y=ascii_lower(b).encode("utf-16-be","surrogatepass")
    x=[int.from_bytes(x[i:i+2],"big") for i in range(0,len(x),2)]
    y=[int.from_bytes(y[i:i+2],"big") for i in range(0,len(y),2)]
    i=j=0
    while i<len(x) and j<len(y):
        if 48<=x[i]<=57 and 48<=y[j]<=57:
            p,q=i,j
            while i<len(x) and 48<=x[i]<=57: i+=1
            while j<len(y) and 48<=y[j]<=57: j+=1
            while p<i and x[p]==48: p+=1
            while q<j and y[q]==48: q+=1
            if i-p!=j-q: return -1 if i-p<j-q else 1
            if x[p:i]!=y[q:j]: return -1 if x[p:i]<y[q:j] else 1
        else:
            if x[i]!=y[j]: return -1 if x[i]<y[j] else 1
            i+=1
            j+=1
    if i<len(x): return 1
    if j<len(y): return -1
    aa,bb=a.encode("utf-16-be","surrogatepass"),b.encode("utf-16-be","surrogatepass")
    return (aa>bb)-(aa<bb)


@dataclass(frozen=True)
class FolderAsset:
    root: Path
    frames: tuple[Path,...]
    fps: float | None
    source_scale: float
    appearance: Path | None
    physics: Path | None
    preview: Path | None


def _number(value,lo,hi,name):
    if type(value) not in (int,float) or not lo<=value<=hi or not math.isfinite(value):
        raise ValueError("Invalid "+name)
    return float(value)


def _metadata(meta):
    if not isinstance(meta,dict) or type(meta.get("schema_version")) not in (int,float) or meta["schema_version"]!=1:
        raise ValueError("Unsupported asset.json schema_version")
    fps=_number(meta["fps"],1,MAX_FPS,"fps") if "fps" in meta else None
    scale=_number(meta.get("source_scale",1),MIN_SCALE,MAX_SCALE,"source_scale")
    return fps,scale


def inspect_asset(folder):
    root=Path(folder).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected asset directory")
    entries={}
    for path in root.iterdir():
        if not path.is_file():
            continue
        name=ascii_lower(path.name)
        if name.endswith(".ply") or name in {"asset.json","appearance.sapp","physics.sphys","preview.jpg"}:
            if name in entries:
                raise ValueError("Ambiguous asset filename: "+path.name)
            entries[name]=path
    names=[p.name for k,p in entries.items() if k.endswith(".ply")]
    if not 1<=len(names)<=MAX_FRAMES:
        raise ValueError("Expected 1..100000 direct PLY files")
    names.sort(key=cmp_to_key(natural_compare))
    fps,scale=None,1.
    manifest=entries.get("asset.json")
    if manifest:
        if manifest.stat().st_size>MAX_MANIFEST_BYTES:
            raise ValueError("asset.json exceeds size limit")
        fps,scale=_metadata(json.loads(manifest.read_text(encoding="utf-8-sig")))
    return FolderAsset(root,tuple(root/n for n in names),fps,scale,
                       entries.get("appearance.sapp"),entries.get("physics.sphys"),entries.get("preview.jpg"))


def write_asset_manifest(folder,*,fps=None,source_scale=1.):
    """Add optional metadata to an existing final PLY folder. Never overwrite.

    No copies, geometry edits, cache generation or implicit physics activation.
    FPS absent means unspecified (manual selection required for timed playback).
    """
    asset=inspect_asset(folder)
    target=asset.root/"asset.json"
    if any(ascii_lower(p.name)=="asset.json" for p in asset.root.iterdir()):
        raise FileExistsError(target)
    meta={"schema_version":1}
    if fps is not None:
        meta["fps"]=_number(fps,1,MAX_FPS,"fps")
    scale=_number(source_scale,MIN_SCALE,MAX_SCALE,"source_scale")
    if scale!=1:
        meta["source_scale"]=scale
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=asset.root,delete=False) as f:
            temp=Path(f.name)
            json.dump(meta,f,indent=2,allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.link(temp,target) # no overwrite; same directory NTFS/ext4
    finally:
        if temp is not None: temp.unlink(missing_ok=True)
    return target


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--fps",type=float)
    parser.add_argument("--source-scale",type=float,default=1.)
    args=parser.parse_args()
    print(write_asset_manifest(args.folder,fps=args.fps,source_scale=args.source_scale))

"""Read-only local Unreal plugin inventory. No engine code is copied.

Static evidence only, not an API/ABI, cooking, stereo or performance test.
Run with the actual installed UE root (including Engine/Build/Build.version).
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

MARKERS={
    "external_import":r"LoadFromFile|LoadFromO4DFile|LoadFileToArray|ImportFile|FactoryCreateFile|ReadPly",
    "source_lineage":r"PackedToSource|SourceToPacked|SourceIndex|OriginalIndex|SourceId|Permutation",
    "gpu_resources":r"FRDGBuilder|FRDGBuffer|FRHIBuffer|RegisterExternalBuffer",
    "lod":r"ClusterHierarchy|LODLevel|LODSelection|ClusterCulling",
    "stereo":r"StereoPass|StereoViewIndex|InstancedStereo|ViewFamily",
    "sort":r"RadixSort|DepthSort|SortKeys",
}
SOURCE_SUFFIXES={".h",".hpp",".cpp",".inl",".usf",".ush",".cs"}
MAX_BYTES=16*1024*1024


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def audit(engine_root,project_root=None):
    root=Path(engine_root).resolve()
    engine=root/"Engine"
    version=read_json(engine/"Build"/"Build.version")
    if (version.get("MajorVersion"),version.get("MinorVersion"))!=(5,9):
        raise ValueError("Expected UE 5.9 installation")
    bases=[("engine",engine/"Plugins")]
    if project_root is not None:
        bases.append(("project",Path(project_root).resolve()/"Plugins"))
    result=[]
    for origin,base in bases:
        if not base.is_dir():
            continue
        for descriptor in sorted(base.rglob("*.uplugin")):
            # Search descriptor metadata as well as filename; do not assume
            # Epic's internal plugin name is the documented display name.
            try:
                meta=read_json(descriptor)
            except (OSError,ValueError):
                if re.search(r"gaussian|splat|nanogs",descriptor.stem,re.I):
                    raise
                continue
            if not isinstance(meta,dict):
                continue
            label=" ".join(str(v) for v in (descriptor.stem,meta.get("FriendlyName",""),meta.get("Description","")))
            if not re.search(r"gaussian|splat|nanogs",label,re.I):
                continue
            parent=descriptor.parent
            modules=[{k:m[k] for k in ("Name","Type","LoadingPhase","PlatformAllowList","TargetAllowList") if k in m}
                     for m in meta.get("Modules",[]) if isinstance(m,dict)]
            hits={k:[] for k in MARKERS}
            sources=0
            skipped=[]
            for sub in ("Source","Shaders"):
                folder=parent/sub
                if not folder.is_dir():
                    continue
                for path in sorted(folder.rglob("*")):
                    if not path.is_file() or path.suffix.lower() not in SOURCE_SUFFIXES:
                        continue
                    rel=path.relative_to(parent).as_posix()
                    if path.stat().st_size>MAX_BYTES:
                        skipped.append(rel)
                        continue
                    sources+=1
                    data=path.read_text(encoding="utf-8",errors="replace")
                    # Paths and line numbers only: no proprietary source text.
                    for name,pattern in MARKERS.items():
                        match=re.search(pattern,data,re.I)
                        if match and len(hits[name])<100:
                            hits[name].append({"file":rel,"line":data.count("\n",0,match.start())+1})
            result.append(dict(origin=origin,name=descriptor.stem,
                descriptor=descriptor.relative_to(base).as_posix(),
                descriptor_sha256=digest(descriptor),version=meta.get("VersionName"),
                experimental=meta.get("IsExperimentalVersion"),
                beta=meta.get("IsBetaVersion"),modules=modules,
                source_files_scanned=sources,skipped_large_files=skipped,
                marker_hits=hits,qualification="not_run"))
    return dict(schema="gs.ue_renderer_inventory.v1",engine_version=version,
                editor_present=(engine/"Binaries"/"Win64"/"UnrealEditor.exe").is_file(),
                plugins=result,qualification="not_run",
                note="Marker hits are navigation hints, not confirmed capabilities. No source text exported.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine-root",required=True,type=Path)
    p.add_argument("--project-root",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    report=audit(a.engine_root,a.project_root)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print(f"Inventoried {len(report['plugins'])} matching plugins; no runtime qualification performed.")

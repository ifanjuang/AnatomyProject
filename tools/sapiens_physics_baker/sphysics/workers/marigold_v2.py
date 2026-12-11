from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

EVENT_PREFIX="SPHYSICS_EVENT="


def emit(event: str, **payload) -> None:
    print(EVENT_PREFIX+json.dumps({"event":event,"time":time.time(),**payload},separators=(",",":")),flush=True)


def parse_args() -> argparse.Namespace:
    p=argparse.ArgumentParser()
    p.add_argument("--repo",required=True)
    p.add_argument("--modality",required=True,choices=["depth","normals","albedo"])
    p.add_argument("--input",required=True)
    p.add_argument("--output-dir",required=True)
    p.add_argument("--max-side",type=int,default=1024,help="0 means official native-resolution mode")
    p.add_argument("--seed",type=int,default=2025)
    p.add_argument("--checkpoint",default=None)
    return p.parse_args()


def round16(value: float) -> int:
    return max(16,int(round(value/16.0))*16)


def target_resolution(width:int,height:int,max_side:int):
    if max_side<=0:
        return None
    scale=min(1.0,float(max_side)/max(width,height))
    return round16(width*scale),round16(height*scale)


def locate_prediction(run_dir:Path) -> Path:
    root=run_dir/"images"/"predictions_npy"
    candidates=sorted(root.rglob("*.npy")) if root.is_dir() else []
    if len(candidates)!=1:
        raise RuntimeError(f"Expected exactly one Marigold prediction under {root}, found {len(candidates)}")
    return candidates[0]


def main() -> int:
    args=parse_args()
    repo=Path(args.repo).resolve()
    infer_script=repo/"scripts"/"infer.py"
    if not infer_script.is_file():
        raise FileNotFoundError(f"Marigold V2 scripts/infer.py not found: {infer_script}")

    import cv2
    import numpy as np

    source=Path(args.input).resolve()
    image=cv2.imread(str(source),cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"Could not read image: {source}")
    source_h,source_w=image.shape[:2]
    target=target_resolution(source_w,source_h,args.max_side)

    out=Path(args.output_dir).resolve()
    out.mkdir(parents=True,exist_ok=True)
    input_dir=out/"_input"
    run_dir=out/"_run"
    input_dir.mkdir(parents=True,exist_ok=True)
    run_dir.mkdir(parents=True,exist_ok=True)

    official_ext={".jpg",".jpeg",".png",".webp"}
    if source.suffix.lower() in official_ext:
        staged=input_dir/(source.stem+source.suffix.lower())
        if not staged.exists():
            try:
                os.link(source,staged)
            except OSError:
                shutil.copy2(source,staged)
    else:
        staged=input_dir/(source.stem+".png")
        if not cv2.imwrite(str(staged),image):
            raise RuntimeError(f"Could not convert unsupported Marigold input to PNG: {source}")

    cmd=[
        sys.executable,str(infer_script),
        "--modality",args.modality,
        "--image_dir",str(input_dir),
        "--output_dir",str(run_dir),
        "--seed",str(args.seed),
    ]
    if args.checkpoint:
        cmd+=["--checkpoint",str(args.checkpoint)]
    if target is not None:
        tw,th=target
        cmd+=["--width",str(tw),"--height",str(th)]

    emit("phase",phase="marigold_inference",progress=0.0,modality=args.modality,
         source_size_hw=[source_h,source_w],
         inference_size_hw=[target[1],target[0]] if target else "native")
    proc=subprocess.Popen(
        cmd,cwd=str(repo),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf-8",errors="replace",bufsize=1
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line.rstrip("\r\n"),flush=True)
    rc=proc.wait()
    if rc!=0:
        raise RuntimeError(f"Marigold V2 inference failed with code {rc}")

    prediction_path=locate_prediction(run_dir)
    arr=np.load(prediction_path)

    if args.modality=="depth":
        arr=np.asarray(arr,dtype=np.float32).squeeze()
        if arr.ndim!=2:
            raise RuntimeError(f"Unexpected Marigold depth shape: {arr.shape}")
        stable_name="depth.npy"
        np.save(out/stable_name,arr.astype(np.float32))
        convention={
            "quantity":"affine-invariant log depth",
            "metric":False,
            "scale_shift_unknown":True,
            "use":"optional relative high-frequency geometry refinement only after alignment",
        }
    elif args.modality=="normals":
        arr=np.asarray(arr,dtype=np.float32)
        if arr.ndim==3 and arr.shape[0]==3:
            chw=arr
        elif arr.ndim==3 and arr.shape[-1]==3:
            chw=np.moveaxis(arr,-1,0)
        else:
            raise RuntimeError(f"Unexpected Marigold normal shape: {arr.shape}")
        mag=np.linalg.norm(chw,axis=0,keepdims=True)
        chw=chw/np.clip(mag,1e-8,None)
        stable_name="normal.npy"
        np.save(out/stable_name,chw.astype(np.float32))
        convention={
            "quantity":"surface normal",
            "coordinate_space":"camera",
            "unit_length":True,
            "use":"optional detail/confidence expert; never replaces macro physics normal directly",
        }
    else:
        arr=np.asarray(arr,dtype=np.float32)
        if arr.ndim==3 and arr.shape[0]==3:
            chw=arr
        elif arr.ndim==3 and arr.shape[-1]==3:
            chw=np.moveaxis(arr,-1,0)
        else:
            raise RuntimeError(f"Unexpected Marigold albedo shape: {arr.shape}")
        chw=np.clip(chw,0.0,1.0)
        stable_name="albedo.npy"
        np.save(out/stable_name,chw.astype(np.float32))
        convention={
            "quantity":"albedo/base-color estimate",
            "training_target_color_space":"linear RGB [0,1]",
            "output_color_space":"sRGB",
            "note":"The released albedo task is defined in linear RGB, while official scripts/infer.py explicitly requests sRGB output from FolderRGBAlbedoPrediction.",
            "ue_texture_srgb":True,
        }

    pred_shape=list(np.load(out/stable_name,mmap_mode="r").shape)
    metadata={
        "schema":"sphysics.marigold_v2.v1",
        "provider":"huawei-bayerlab/marigold-v2",
        "modality":args.modality,
        "source_size_hw":[int(source_h),int(source_w)],
        "inference_size_hw":[int(target[1]),int(target[0])] if target else "native",
        "prediction_shape":pred_shape,
        "seed":int(args.seed),
        "checkpoint":str(args.checkpoint) if args.checkpoint else "official_default_for_modality",
        "convention":convention,
        "official_raw_prediction":str(prediction_path),
    }
    (out/"meta.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    emit("phase",phase="marigold_inference",progress=1.0,modality=args.modality,prediction=stable_name)
    return 0


if __name__=="__main__":
    raise SystemExit(main())

"""Validated helpers for VGGT-Omega camera/depth artifacts.

VGGT-Omega extrinsics follow the upstream OpenCV convention: camera-from-world [R|t].
This module never assumes VGGT scene units are metric. Ratios based on camera baseline /
depth are scale-invariant and safe for view ranking; metric translation is solved later
against Depth Pro 2 + dense correspondences.
"""
from __future__ import annotations
import math
from pathlib import Path
import numpy as np


def _strip_batch(a: np.ndarray, tail_ndim: int) -> np.ndarray:
    a=np.asarray(a)
    while a.ndim > tail_ndim and a.shape[0] == 1:
        a=a[0]
    return a


def load_geometry(path: str | Path) -> dict:
    with np.load(path) as f:
        ext=_strip_batch(f['extrinsics'],3).astype(np.float64,copy=False)
        intr=_strip_batch(f['intrinsics'],3).astype(np.float64,copy=False)
        depth=_strip_batch(f['depth'],3).astype(np.float32,copy=False)
        conf=_strip_batch(f['depth_conf'],3).astype(np.float32,copy=False)
    if depth.ndim==4 and depth.shape[-1]==1: depth=depth[...,0]
    if conf.ndim==4 and conf.shape[-1]==1: conf=conf[...,0]
    if ext.ndim!=3 or ext.shape[1:]!=(3,4): raise ValueError(f'Unexpected VGGT extrinsics shape {ext.shape}')
    n=len(ext)
    if intr.shape!=(n,3,3): raise ValueError(f'Unexpected VGGT intrinsics shape {intr.shape}')
    if depth.ndim!=3 or depth.shape[0]!=n: raise ValueError(f'Unexpected VGGT depth shape {depth.shape}')
    if conf.shape!=depth.shape: raise ValueError(f'Unexpected VGGT confidence shape {conf.shape}')
    if not np.isfinite(ext).all() or not np.isfinite(intr).all(): raise ValueError('Nonfinite VGGT camera parameters')
    for i,e in enumerate(ext):
        r=e[:,:3]
        if not np.allclose(r@r.T,np.eye(3),atol=2e-3) or not np.isclose(np.linalg.det(r),1,atol=2e-3):
            raise ValueError(f'Invalid VGGT rotation at view {i}')
    if np.any(intr[:,0,0]<=0) or np.any(intr[:,1,1]<=0): raise ValueError('Invalid VGGT focal length')
    return dict(extrinsics=ext,intrinsics=intr,depth=depth,depth_conf=conf)


def camera_center(extrinsic: np.ndarray) -> np.ndarray:
    e=np.asarray(extrinsic,dtype=np.float64)
    r,t=e[:,:3],e[:,3]
    return -r.T@t


def camera_centers(extrinsics: np.ndarray) -> np.ndarray:
    return np.stack([camera_center(e) for e in np.asarray(extrinsics)],axis=0)


def rotation_angle_deg(r: np.ndarray) -> float:
    x=(np.trace(np.asarray(r,dtype=np.float64))-1)/2
    return math.degrees(math.acos(float(np.clip(x,-1,1))))


def relative_camera(anchor_extrinsic: np.ndarray, other_extrinsic: np.ndarray) -> tuple[np.ndarray,np.ndarray]:
    """Return X_other = R X_anchor + t in VGGT scene units."""
    a=np.asarray(anchor_extrinsic,dtype=np.float64); b=np.asarray(other_extrinsic,dtype=np.float64)
    ra,ta=a[:,:3],a[:,3]; rb,tb=b[:,:3],b[:,3]
    r=rb@ra.T
    t=tb-r@ta
    return r,t


def confidence_summary(conf: np.ndarray, depth: np.ndarray) -> dict:
    c=np.asarray(conf,dtype=np.float64); d=np.asarray(depth,dtype=np.float64)
    valid=np.isfinite(c)&np.isfinite(d)&(d>0)
    if not valid.any(): return dict(median=None,q25=None,q75=None,valid_fraction=0.)
    x=c[valid]
    return dict(median=float(np.median(x)),q25=float(np.quantile(x,.25)),q75=float(np.quantile(x,.75)),valid_fraction=float(valid.mean()))


def scale_invariant_pose_metrics(extrinsics: np.ndarray, depth: np.ndarray, anchor_index: int=0) -> list[dict]:
    ext=np.asarray(extrinsics,dtype=np.float64); dep=np.asarray(depth,dtype=np.float64)
    if not 0<=anchor_index<len(ext): raise IndexError(anchor_index)
    centers=camera_centers(ext); a=ext[anchor_index]; ca=centers[anchor_index]
    da=dep[anchor_index]; valid=np.isfinite(da)&(da>0); med=float(np.median(da[valid])) if valid.any() else float('nan')
    out=[]
    za=a[:,:3].T@np.array([0.,0.,1.])
    for i,e in enumerate(ext):
        r,_=relative_camera(a,e)
        c=centers[i]
        baseline=float(np.linalg.norm(c-ca))
        baseline_ratio=baseline/med if np.isfinite(med) and med>0 else None
        zi=e[:,:3].T@np.array([0.,0.,1.])
        dir_angle=math.degrees(math.acos(float(np.clip(np.dot(za,zi)/(np.linalg.norm(za)*np.linalg.norm(zi)),-1,1))))
        vec_anchor=a[:,:3]@(c-ca)
        out.append(dict(index=i,rotation_deg=rotation_angle_deg(r),forward_angle_deg=dir_angle,
                        baseline=baseline,baseline_depth_ratio=float(baseline_ratio) if baseline_ratio is not None else None,
                        baseline_vector_anchor=vec_anchor.tolist()))
    return out


def native_intrinsics(camera_json: str | Path, index: int) -> dict:
    """Map VGGT padded/preprocessed K back to the original image pixel frame.

    This mirrors upstream center-crop -> resize -> common center-pad preprocessing.
    It returns separate fx/fy plus a single conservative focal suitable for Sharp2's
    centered-pinhole CLI. No metric-scene assumption is involved.
    """
    import json
    from PIL import Image
    meta=json.loads(Path(camera_json).read_text(encoding='utf-8'))
    images=meta.get('images') or []; Ks=np.asarray(meta.get('intrinsics'),dtype=float)
    if not 0<=index<len(images) or Ks.shape[0]!=len(images):raise IndexError(index)
    resolution=int(meta.get('image_resolution',512));mode=str(meta.get('mode','balanced'));hw=meta.get('preprocessed_hw')
    if not (isinstance(hw,list) and len(hw)==2):raise ValueError('VGGT camera metadata lacks preprocessed_hw; regenerate with current worker')
    Hc,Wc=map(int,hw);K=Ks[index]
    with Image.open(images[index]) as im:W0,H0=im.size
    # Mirror _crop_to_supported_aspect_ratio.
    ar=H0/max(W0,1);left=top=0;cw,ch=W0,H0
    if ar<.5:
        cw=min(W0,max(1,int(round(H0/.5))));left=max((W0-cw)//2,0)
    elif ar>2.0:
        ch=min(H0,max(1,int(round(W0*2.0))));top=max((H0-ch)//2,0)
    ar2=ch/max(cw,1);patch=16
    if mode=='balanced':
        tokens=(resolution//patch)**2;wp=max(1,int(np.round(np.sqrt(tokens/ar2))));hp=max(1,int(np.round(tokens/wp)));th,tw=hp*patch,wp*patch
    elif mode=='max_size':
        def rm(v):return max(patch,int(np.round(float(v)/patch))*patch)
        if ar2>=1:th,tw=resolution,rm(resolution/ar2)
        else:tw,th=resolution,rm(resolution*ar2)
    else:raise ValueError('unsupported VGGT mode')
    pad_left=(Wc-tw)//2;pad_top=(Hc-th)//2
    sx=cw/tw;sy=ch/th
    fx=float(K[0,0]*sx);fy=float(K[1,1]*sy)
    cx=float((K[0,2]-pad_left)*sx+left);cy=float((K[1,2]-pad_top)*sy+top)
    focal=math.sqrt(max(fx*fy,1e-12));anis=abs(fx-fy)/max(focal,1e-12)
    return {'fx':fx,'fy':fy,'cx':cx,'cy':cy,'focal_px':focal,'anisotropy':anis,'image_size':[W0,H0],
            'center_offset_px':[cx-W0/2,cy-H0/2],'source':'vggt-omega-remapped'}

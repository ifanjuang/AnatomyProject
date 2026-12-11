"""Calibrate the common VGGT scene scale and safely reuse it for non-overlapping rear views.

VGGT-Omega predicts all cameras/depths of one inference in one common *relative* scene frame.
Near-front synthetic views can therefore recover a metric meters-per-VGGT-unit scale using
Depth Pro 2 + RoMa. The robust common scale can then place rear views that cannot directly
match the real front image, provided they are validated against an approved Back Anchor and
their DP2 depth agrees with globally scaled VGGT depth.

This never turns the synthetic Back Anchor into metric ground truth. The metric calibration
comes only from real-anchor-overlapping views.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from vggt_geometry import load_geometry, relative_camera


def calibrate(pose_reports: list[dict[str, Any]], min_count: int = 2, max_relative_mad: float = .30) -> dict[str, Any]:
    vals=[]
    for r in pose_reports:
        if r.get('accepted') and r.get('translation_scale') is not None:
            x=float(r['translation_scale'])
            if math.isfinite(x) and x>0: vals.append(x)
    if len(vals)<min_count:
        return {'accepted':False,'reason':'insufficient_front_scale_calibrators','count':len(vals)}
    a=np.asarray(vals,float);med=float(np.median(a));mad=float(np.median(np.abs(a-med)));rel=float(mad/max(med,1e-12))
    inlier=np.abs(a-med)<=max(3*1.4826*mad,.12*med,1e-9)
    if not inlier.any():return {'accepted':False,'reason':'no_scale_inliers','count':len(vals)}
    scale=float(np.median(a[inlier]));spread=float(np.max(np.abs(a[inlier]-scale))/max(scale,1e-12)) if inlier.sum()>1 else 0.0
    accepted=bool(rel<=max_relative_mad and spread<=.45)
    confidence=float(np.clip(1.-rel/max(max_relative_mad,1e-6),0,1))*float(min(1.,len(vals)/2))
    return {'accepted':accepted,'meters_per_vggt_unit':scale,'count':len(vals),'inlier_count':int(inlier.sum()),'median':med,'mad':mad,'relative_mad':rel,'max_inlier_relative_deviation':spread,'confidence':confidence,
            'source':'front-overlap DP2 + RoMa pose-scale reports','reason':None if accepted else 'unstable_common_vggt_scale'}


def _preprocess_layout(camera_json: str | Path, index: int):
    meta=json.loads(Path(camera_json).read_text(encoding='utf-8'));images=meta.get('images') or []
    if not 0<=index<len(images):raise IndexError(index)
    resolution=int(meta.get('image_resolution',512));mode=str(meta.get('mode','balanced'));hw=meta.get('preprocessed_hw')
    if not (isinstance(hw,list) and len(hw)==2):raise ValueError('VGGT metadata lacks preprocessed_hw')
    Hc,Wc=map(int,hw)
    with Image.open(images[index]) as im:W0,H0=im.size
    ar=H0/max(W0,1);left=top=0;cw,ch=W0,H0
    if ar<.5:
        cw=min(W0,max(1,int(round(H0/.5))));left=max((W0-cw)//2,0)
    elif ar>2.0:
        ch=min(H0,max(1,int(round(W0*2.0))));top=max((H0-ch)//2,0)
    ar2=ch/max(cw,1);patch=16
    if mode=='balanced':
        tokens=(resolution//patch)**2;wp=max(1,int(np.round(np.sqrt(tokens/ar2))));hp=max(1,int(np.round(tokens/wp)));th,tw=hp*patch,wp*patch
    elif mode=='max_size':
        rm=lambda v:max(patch,int(np.round(float(v)/patch))*patch)
        if ar2>=1:th,tw=resolution,rm(resolution/ar2)
        else:tw,th=resolution,rm(resolution*ar2)
    else:raise ValueError('unsupported VGGT mode')
    return dict(image=str(Path(images[index]).resolve()),native_size=(W0,H0),crop=(left,top,cw,ch),target=(tw,th),pad=((Wc-tw)//2,(Hc-th)//2),common=(Wc,Hc))


def _resize_weighted(values: np.ndarray, valid: np.ndarray, size: tuple[int,int]) -> np.ndarray:
    val=np.where(valid,values,0).astype(np.float32);wei=valid.astype(np.float32)
    v=np.asarray(Image.fromarray(val,mode='F').resize(size,Image.Resampling.BILINEAR),np.float32)
    w=np.asarray(Image.fromarray(wei,mode='F').resize(size,Image.Resampling.BILINEAR),np.float32)
    out=np.full((size[1],size[0]),np.nan,np.float32);ok=w>.25;out[ok]=v[ok]/np.maximum(w[ok],1e-6);return out


def vggt_depth_native(geometry_npz: str | Path, camera_json: str | Path, index: int) -> np.ndarray:
    g=load_geometry(geometry_npz);d=np.asarray(g['depth'][index],np.float32);lay=_preprocess_layout(camera_json,index)
    W0,H0=lay['native_size'];left,top,cw,ch=lay['crop'];tw,th=lay['target'];pl,pt=lay['pad']
    if d.shape[0]<pt+th or d.shape[1]<pl+tw:raise ValueError('VGGT depth/preprocessing shape mismatch')
    crop=d[pt:pt+th,pl:pl+tw];valid=np.isfinite(crop)&(crop>0);native_crop=_resize_weighted(crop,valid,(cw,ch))
    full=np.full((H0,W0),np.nan,np.float32);full[top:top+ch,left:left+cw]=native_crop;return full


def _load_dp2(path: str | Path, metric_scale: float):
    s=float(metric_scale)
    if not math.isfinite(s) or s<=0:raise ValueError('invalid DP2 metric scale')
    with np.load(path) as f:d=np.asarray(f['depth'],np.float32)*s
    if d.ndim!=2:raise ValueError('invalid DP2 depth')
    return d


def depth_consistency(candidate_depth_npz: str | Path, candidate_metric_scale: float, subject_mask: str | Path,
                      geometry_npz: str | Path, camera_json: str | Path, candidate_index: int, meters_per_vggt_unit: float,
                      max_median_relative_error: float=.28, min_good_fraction: float=.50) -> dict[str, Any]:
    dp=_load_dp2(candidate_depth_npz,candidate_metric_scale);vg=vggt_depth_native(geometry_npz,camera_json,candidate_index)
    vg=_resize_weighted(vg,np.isfinite(vg)&(vg>0),(dp.shape[1],dp.shape[0]))
    with Image.open(subject_mask) as im:m=np.asarray(im.convert('L').resize((dp.shape[1],dp.shape[0]),Image.Resampling.NEAREST))>=128
    vgm=vg*float(meters_per_vggt_unit);valid=m&np.isfinite(dp)&(dp>0)&np.isfinite(vgm)&(vgm>0)
    if int(valid.sum())<64:return {'accepted':False,'reason':'insufficient_subject_depth_overlap','valid_pixels':int(valid.sum())}
    rel=np.abs(vgm[valid]-dp[valid])/np.maximum(dp[valid],1e-6);med=float(np.median(rel));good=float(np.mean(rel<=.35));ratio=float(np.median(dp[valid]/np.maximum(vgm[valid],1e-6)))
    accepted=bool(med<=max_median_relative_error and good>=min_good_fraction and .65<=ratio<=1.55)
    quality=float(np.clip((1-med/max(max_median_relative_error,1e-6))*.6+good*.4,0,1))
    return {'accepted':accepted,'valid_pixels':int(valid.sum()),'median_relative_error':med,'good_fraction':good,'median_dp2_to_scaled_vggt_ratio':ratio,'quality':quality,
            'thresholds':{'max_median_relative_error':max_median_relative_error,'min_good_fraction':min_good_fraction,'ratio':[.65,1.55]},'reason':None if accepted else 'scaled_vggt_dp2_depth_disagreement'}


def pose_from_global_scale(geometry_npz: str | Path, anchor_index: int, candidate_index: int, calibration: dict[str, Any],
                           depth_check: dict[str, Any]) -> dict[str, Any]:
    if not calibration.get('accepted'):return {'accepted':False,'reason':'global_scale_not_calibrated'}
    if not depth_check.get('accepted'):return {'accepted':False,'reason':'global_scale_depth_check_failed','depth_check':depth_check}
    scale=float(calibration['meters_per_vggt_unit']);g=load_geometry(geometry_npz);R,t=relative_camera(g['extrinsics'][anchor_index],g['extrinsics'][candidate_index]);tm=scale*t;Rt=R.T;inv=-Rt@tm
    support=float(np.clip(math.sqrt(max(float(calibration.get('confidence',0)),0)*max(float(depth_check.get('quality',0)),0)),0,1))
    return {'accepted':True,'translation_scale':scale,'relative_mad':float(calibration.get('relative_mad',0)),'matches':0,
            'vggt_global_support':support,'candidate_depth_consistency_ratio':float(depth_check.get('good_fraction',0)),'median_candidate_depth_relative_error':float(depth_check.get('median_relative_error',1)),
            'candidate_from_anchor_R':R.tolist(),'candidate_from_anchor_t_m':tm.tolist(),'anchor_from_candidate_R':Rt.tolist(),'anchor_from_candidate_t_m':inv.tolist(),
            'pose_source':'vggt-omega-common-frame + front-calibrated metric scale','calibration':calibration,'depth_check':depth_check,
            'note':'No direct front/rear 2D correspondences are claimed; rear metric placement uses VGGT common scene scale calibrated only from real-front-overlap views and independently checked against candidate DP2 depth.'}

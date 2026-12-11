"""Offline depth diagnostics using gsplat center-ray attributes, not ray tracing.
Keep clipping independent of the moment window; detect contributions outside it.
"""
from dataclasses import dataclass
import numpy as np
import torch
from depth_evidence import depth_range, decode, render_features


def pixel_intrinsics(K, from_center, to_center):
    """Shift principal point only. 0=index-centered, .5=half-pixel centered."""
    if from_center not in (0.,.5) or to_center not in (0.,.5):
        raise ValueError('Explicit supported pixel-center convention required')
    k=K.clone() if isinstance(K,torch.Tensor) else np.array(K,dtype=float,copy=True)
    if k.shape!=(3,3):
        raise ValueError('Expected 3x3 intrinsics')
    k[:2,2]+=to_center-from_center
    return k


def center_ray_variance_z(means,quats,scales):
    """Camera-Z variance of a Gaussian restricted to the ray through its center.
    FP32/FP64 tensor calculation, WXYZ, linear positive scales. No matrix inverse.
    Origin is undefined and rejected. Not a per-pixel ray statistic.
    """
    if (means.ndim!=2 or means.shape[1]!=3 or quats.shape!=(len(means),4)
            or scales.shape!=means.shape or not all(a.device==means.device and a.dtype==means.dtype and a.is_floating_point() and bool(torch.isfinite(a).all()) for a in (means,quats,scales))
            or bool((scales<=0).any())):
        raise ValueError('Invalid Gaussian geometry')
    norm=torch.linalg.vector_norm(means,dim=1,keepdim=True)
    qnorm=torch.linalg.vector_norm(quats,dim=1,keepdim=True)
    if bool(((norm<=0)|~torch.isfinite(norm)|(qnorm<=0)|~torch.isfinite(qnorm)).any()):
        raise ValueError('Undefined ray or orientation')
    d=means/norm; q=quats/qnorm; w,v=q[:,:1],q[:,1:]
    cross=torch.cross(v,d,dim=1)
    local=d-2*w*cross+2*torch.cross(v,cross,dim=1)
    denom=torch.linalg.vector_norm(local/scales,dim=1)
    var=(d[:,2]/denom).square()
    if bool((~torch.isfinite(denom)|(denom<=0)|~torch.isfinite(var)|((d[:,2]!=0)&(var<=0))).any()):
        raise ValueError('Ray variance exceeds numeric range')
    return var


@dataclass(frozen=True)
class RefinedEvidence:
    alpha: np.ndarray
    mean_m: np.ndarray
    std_m: np.ndarray
    median_lo_m: np.ndarray
    median_hi_m: np.ndarray
    valid: np.ndarray
    outside_fraction: np.ndarray
    thickness_std_m: np.ndarray
    combined_std_m: np.ndarray


def refined_decode(features,alpha,window,cuts=(),*,max_outside_fraction=1e-5,
                   max_combined_std_m=None,**policy):
    """Decode clipped-window moments plus outside mass and mean thickness.
    Combined dispersion is a diagnostic proxy, not true visibility uncertainty.
    """
    near,far=window; c=depth_range(near,far,cuts)
    if len(c)>28 or not 0<=max_outside_fraction<=1e-3 or (max_combined_std_m is not None and (not np.isfinite(max_combined_std_m) or max_combined_std_m<=0)):
        raise ValueError('Invalid refined evidence policy')
    f,a=np.asarray(features,float),np.asarray(alpha,float)
    if f.shape!=a.shape+(4+len(c),):
        raise ValueError('Invalid refined feature layout')
    b=decode(f[...,:2+len(c)],a,near,far,c,**policy)
    with np.errstate(divide='ignore',invalid='ignore',over='ignore'):
        outside=f[...,-2]/a; thickness=(far-near)*np.sqrt(f[...,-1]/a)
    good=np.isfinite(outside)&(outside>=0)&(outside<=1+2e-6)&np.isfinite(thickness)
    combined=np.hypot(b.std_m,thickness)
    valid=b.valid&good&(outside<=max_outside_fraction)&np.isfinite(combined)
    if max_combined_std_m is not None:
        valid &= combined<=max_combined_std_m
    return RefinedEvidence(b.alpha,b.mean_m,b.std_m,b.median_lo_m,b.median_hi_m,valid,
                           np.where(good,outside,np.nan),np.where(good,thickness,np.nan),
                           np.where(good,combined,np.nan))


def render_refined(means,quats,scales,opacities,K,width,height,*,clip,window,
                   source_pixel_center,cuts=(),rasterize=None):
    """Return features and alpha; use same window/cuts in refined_decode.
    All relevant geometry within clip participates, including outside window.
    Caller uses pixel_intrinsics(K, source_pixel_center, 0) for calibration.
    """
    near,far=clip; lo,hi=window
    depth_range(near,far,()); c=depth_range(lo,hi,cuts)
    if not near<=lo<hi<=far or len(c)>28:
        raise ValueError('Moment window must lie within clipping range')
    span=hi-lo
    def builder(p,q,s):
        z=p[:,2]; u=((z-lo)/span).clamp(0,1)
        included=(z>=near)&(z<=far)
        # Never evaluate a ray at a clipped center (including camera origin).
        var=torch.zeros_like(z)
        if bool(included.any()):
            var[included]=center_ray_variance_z(p[included],q[included],s[included])
        cols=[u,u.square()]; cols.extend((z<=float(v)).to(u.dtype) for v in c)
        cols.extend((((z<lo)|(z>hi)).to(u.dtype),var/span/span))
        return torch.stack(cols,dim=1)
    return render_features(means,quats,scales,opacities,pixel_intrinsics(K,source_pixel_center,.5),
                           width,height,near,far,rasterize=rasterize,feature_builder=builder)

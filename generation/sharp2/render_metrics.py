"""Paired source-view diagnostics on a fixed reference mask; no automatic promotion."""
import numpy as np

def measure(rgb, alpha, target, mask, *, depth=None, target_depth=None):
    rgb, alpha, target = (np.asarray(x,dtype=np.float64) for x in (rgb,alpha,target))
    mask=np.asarray(mask)
    if rgb.ndim!=3 or rgb.shape[-1]!=3 or target.shape!=rgb.shape or alpha.shape!=rgb.shape[:2] or mask.shape!=alpha.shape or mask.dtype!=np.bool_ or not mask.any():
        raise ValueError('invalid paired raster or empty fixed mask')
    if any(not np.isfinite(x).all() or np.any((x<0)|(x>1)) for x in (rgb,alpha,target)):
        raise ValueError('invalid normalized raster')
    err=rgb[mask]-target[mask]; mse=float(np.mean(err**2))
    grad=[]
    for axis in (0,1):
        valid=(mask[1:]&mask[:-1]) if axis==0 else (mask[:,1:]&mask[:,:-1])
        if valid.any(): grad.append(float(np.mean(abs(np.diff(rgb,axis=axis)[valid]-np.diff(target,axis=axis)[valid]))))
    out=dict(mse=mse, psnr_db=float(-10*np.log10(max(mse,1e-12))), mae=float(np.mean(abs(err))), alpha_mean=float(alpha[mask].mean()), opaque_fraction=float(np.mean(alpha[mask]>=.95)), gradient_mae=float(np.mean(grad)) if grad else None, pixels=int(mask.sum()))
    if (depth is None)!=(target_depth is None): raise ValueError('paired axial depth required')
    if depth is not None:
        d,t=(np.asarray(x,dtype=float) for x in (depth,target_depth))
        if d.shape!=mask.shape or t.shape!=mask.shape: raise ValueError('depth shape mismatch')
        ref=mask&np.isfinite(t)&(t>0); valid=ref&np.isfinite(d)&(d>0)&(alpha>1e-6)
        out['depth_valid_fraction']=float(valid.sum()/ref.sum()) if ref.any() else None
        out['depth_log_mae']=float(np.mean(abs(np.log(d[valid])-np.log(t[valid])))) if valid.any() else None
        # Fixed reference denominator, missing samples charged one log unit.
        # Separate coverage gates still prohibit holes hiding large residuals.
        out['depth_fixed_log_error']=float((np.sum(abs(np.log(d[valid])-np.log(t[valid])))+int(ref.sum()-valid.sum()))/ref.sum()) if ref.any() else None
    return out

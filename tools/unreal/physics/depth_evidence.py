"""Depth evidence from alpha-composited 3DGS center depths, not ray hits.
No color or geometry changes. CPU decoder and optional CUDA gsplat adapter.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class DepthEvidence:
    alpha: np.ndarray
    mean_m: np.ndarray
    std_m: np.ndarray
    median_lo_m: np.ndarray
    median_hi_m: np.ndarray
    valid: np.ndarray


def depth_range(near, far, cuts):
    c = np.asarray(cuts, dtype=np.float64)
    if (not np.isfinite(near) or not np.isfinite(far) or not 0 < near < far
            or c.ndim != 1 or len(c) > 30 or not np.isfinite(c).all()
            or np.any(c <= near) or np.any(c >= far) or np.any(np.diff(c) <= 0)):
        raise ValueError('Invalid depth range or CDF cuts')
    return c


def decode(features, alpha, near, far, cuts=(), *, min_alpha=.9,
           max_std_m=.03, max_median_width_m=None, tolerance=2e-6):
    """Decode premultiplied sums of normalized z, z^2 and CDF indicators.
    Median bounds are conditional on accumulated opacity, not a ray hit.
    Invalid/empty pixels are excluded from calibration. Bounds are optional.
    """
    c = depth_range(near, far, cuts)
    f, a = np.asarray(features, float), np.asarray(alpha, float)
    if a.ndim != 2 or f.shape != a.shape + (2 + len(c),):
        raise ValueError('Expected H x W alpha and matching premultiplied features')
    if (not 0 < min_alpha <= 1 or not np.isfinite(max_std_m) or max_std_m <= 0
            or not 0 < tolerance <= 1e-4
            or (max_median_width_m is not None and (not len(c)
                or not np.isfinite(max_median_width_m) or max_median_width_m <= 0))):
        raise ValueError('Invalid evidence policy')
    good = np.isfinite(a) & (a > 0) & (a <= 1 + tolerance) & np.isfinite(f).all(axis=-1)
    safe = np.where(good, a, 1.)
    with np.errstate(invalid='ignore', over='ignore', divide='ignore'):
        m = f / safe[..., None]
        u, v = m[..., 0], m[..., 1]
        var = v - u*u
    good &= ((u >= -tolerance) & (u <= 1+tolerance) & (v >= -tolerance)
             & (v <= u+tolerance) & (var >= -tolerance))
    mean = near + (far-near)*np.clip(u, 0, 1)
    # Conservative numerical floor for a difference of two FP32 moments.
    std = (far-near)*np.sqrt(np.maximum(var, 0)+tolerance)
    lo = np.full(a.shape, np.nan); hi = lo.copy()
    if len(c):
        cdf = m[..., 2:]
        good &= ((cdf >= -tolerance).all(axis=-1) & (cdf <= 1+tolerance).all(axis=-1)
                 & (np.diff(cdf, axis=-1) >= -tolerance).all(axis=-1))
        edges = np.r_[near, c, far]
        # Uncertain CDF values around 0.5 widen rather than narrow the bracket.
        lo = edges[np.sum(cdf < .5-tolerance, axis=-1)]
        hi = edges[1+np.sum(cdf < .5+tolerance, axis=-1)]
    valid = good & (a >= min_alpha) & (std <= max_std_m)
    if max_median_width_m is not None:
        valid &= hi-lo <= max_median_width_m
    return DepthEvidence(a.copy(), np.where(good,mean,np.nan),
                         np.where(good,std,np.nan), np.where(good,lo,np.nan),
                         np.where(good,hi,np.nan), valid)


def calibration_inputs(evidence, target_confidence):
    """Keep target confidence unchanged on admitted pixels; no fake probability."""
    c = np.asarray(target_confidence, float)
    if c.shape != evidence.valid.shape or not np.isfinite(c).all() or np.any((c<0)|(c>1)):
        raise ValueError('Invalid target confidence raster')
    return np.where(evidence.valid, evidence.mean_m, np.nan), np.where(evidence.valid,c,0.)


def render_features(means, quats, scales, opacities, K, width, height,
                    near, far, cuts=(), *, rasterize=None, feature_builder=None):
    """One camera, OpenCV camera-space meters; WXYZ, linear scales/opacity.
    Uses native gsplat N-D features with zero background and no SH. A caller
    must choose a clipping range covering all relevant layers, not a body ROI.
    rasterize is injectable for API-contract tests only.
    """
    import torch
    c = depth_range(near, far, cuts)
    n = len(means)
    tensors = (means, quats, scales, opacities, K)
    if (not all(isinstance(t,torch.Tensor) for t in tensors)
            or not n or means.shape != (n,3) or quats.shape != (n,4)
            or scales.shape != (n,3) or opacities.shape != (n,) or K.shape != (3,3)
            or not all(t.device == means.device and t.dtype == torch.float32 and bool(torch.isfinite(t).all()) for t in tensors)
            or bool((scales<=0).any()) or bool((opacities<0).any()) or bool((opacities>1).any())
            or bool((torch.linalg.vector_norm(quats,dim=1)<=1e-8).any())
            or type(width) is not int or type(height) is not int or min(width,height)<2):
        raise ValueError('Invalid decoded GS tensors or image size')
    k = K.detach().cpu().numpy()
    if k[0,0]<=0 or k[1,1]<=0 or not np.allclose(k,[[k[0,0],0,k[0,2]],[0,k[1,1],k[1,2]],[0,0,1]],rtol=0,atol=1e-7):
        raise ValueError('Expected zero-skew pinhole camera')
    if rasterize is None:
        if not means.is_cuda:
            raise RuntimeError('gsplat depth rendering requires CUDA')
        from gsplat import rasterization as rasterize
    with torch.inference_mode():
        if feature_builder is None:
            z = means[:,2]
            u = ((z-near)/(far-near)).clamp(0,1)
            cols = [u,u.square()]
            cols.extend((z<=float(v)).to(u.dtype) for v in c)
            features = torch.stack(cols,dim=1).contiguous()
            del cols,u
        else:
            features = feature_builder(means,quats,scales).contiguous()
        if (features.ndim!=2 or features.shape[0]!=n or not 1<=features.shape[1]<=32
                or features.device!=means.device or features.dtype!=means.dtype
                or not bool(torch.isfinite(features).all())):
            raise ValueError('Invalid rasterization features')
        image, alpha, _ = rasterize(means,quats,scales,opacities,features,
            torch.eye(4,device=means.device,dtype=means.dtype)[None],K[None],width,height,
            near_plane=near,far_plane=far,radius_clip=0.,sh_degree=None,
            backgrounds=torch.zeros((1,features.shape[1]),device=means.device,dtype=means.dtype),
            render_mode='RGB',packed=True,rasterize_mode='classic')
        if image.shape != (1,height,width,features.shape[1]) or alpha.shape != (1,height,width,1):
            raise RuntimeError('Unexpected gsplat output shape')
        return image[0].detach().cpu().numpy(),alpha[0,...,0].detach().cpu().numpy()

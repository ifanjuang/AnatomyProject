"""Direct RGB contribution mass and residual attribution by reverse-mode AD.

For linear RGB alpha compositing, d RGB[p,c] / d color[i,c] = T_i(p) a_i(p).
Use two independent color channels to accumulate two weighted pixel sums in a
single backward pass. No projection-ID heuristic and no new gsplat kernel.
Only valid for independent, linear RGB channels (no SH or postprocessing).
"""
import numpy as np

def attribute(render, colors, target, mask, torch, *, rtol=2e-3, atol=1e-4, return_tensors=False):
    if colors.ndim!=2 or colors.shape[1]!=3 or target.ndim!=3 or target.shape[-1]!=3 or mask.shape!=target.shape[:2] or mask.dtype!=torch.bool or not bool(mask.any()):
        raise ValueError('invalid contribution inputs')
    if not bool(torch.isfinite(target).all()) or not bool(((target>=0)&(target<=1)).all()):
        raise ValueError('invalid target')
    with torch.enable_grad():
        c=colors.detach().clone().requires_grad_(True)
        rgb,alpha=render(c)
        if rgb.shape!=target.shape or alpha.shape!=mask.shape:
            raise ValueError('invalid contribution raster')
        if not bool(torch.isfinite(rgb).all() and torch.isfinite(alpha).all()) or not bool(((alpha>=0)&(alpha<=1)).all()):
            raise ValueError('invalid raster values')
        # Stop gradients through the residual: attribute existing error, do not
        # compute the gradient of an RGB fitting objective.
        error=(rgb.detach()-target).abs().mean(dim=-1)*mask
        m=mask.to(rgb.dtype)
        loss=(rgb[...,0]*m+rgb[...,1]*error).sum()
        g,=torch.autograd.grad(loss,c)
    mass=g[:,0].detach(); weighted=g[:,1].detach()
    if not bool(torch.isfinite(g).all()) or bool((g < -atol).any()) or bool((g[:,2].abs()>atol).any()):
        raise RuntimeError('nonlinear or invalid RGB contribution gradient')
    if not bool(torch.isclose(mass.sum(),(alpha.detach()*m).sum(),rtol=rtol,atol=atol)) or not bool(torch.isclose(weighted.sum(),(alpha.detach()*error).sum(),rtol=rtol,atol=atol)):
        raise RuntimeError('RGB gradients disagree with raster alpha mass')
    # Conditional mean error is useful for ranking small splats; keep absolute
    # mass separately so tiny, nearly invisible splats do not dominate.
    mass=mass.clamp_min(0); weighted=weighted.clamp_min(0)
    mean=torch.where(mass>0,weighted/mass.clamp_min(torch.finfo(mass.dtype).tiny),torch.zeros_like(mass))
    result=dict(visible_mass=mass,weighted_residual=weighted,mean_residual=mean)
    return result if return_tensors else {k:v.cpu().numpy() for k,v in result.items()}


def attribute_features(rgb, alpha, color_leaf, fields, mask, torch, *,
                       retain_graph=False, rtol=2e-3, atol=1e-4):
    """Read-only weighted sums of detached pixel features, including signed xy.

    Same linear independent RGB contract as attribute(). Fields are H,W,F
    floating features on the actual evaluation raster, not SH coefficients.
    One channel is reserved for support mass; three fields per backward.
    Checks aggregate conservation and per-row bounds, not native per-ID parity.
    Caller owns the render graph and must not mutate it during attribution.
    """
    if (rgb.ndim != 3 or rgb.shape[-1] != 3 or alpha.shape != rgb.shape[:2]
            or mask.shape != alpha.shape or mask.dtype != torch.bool
            or fields.ndim != 3 or fields.shape[:2] != mask.shape
            or not 1 <= fields.shape[-1] <= 12
            or color_leaf.ndim != 2 or color_leaf.shape[1] != 3
            or not color_leaf.is_leaf or not color_leaf.requires_grad
            or not rgb.requires_grad or not color_leaf.shape[0]):
        raise ValueError('invalid feature attribution shapes or graph')
    if (any(v.device != rgb.device for v in (alpha, mask, fields, color_leaf))
            or any(v.dtype != rgb.dtype for v in (alpha, fields, color_leaf))
            or rgb.dtype not in (torch.float32, torch.float64)
            or not 0 <= rtol <= .01 or not 0 <= atol <= .001):
        raise ValueError('invalid feature attribution dtype/device/tolerance')
    if not bool(torch.isfinite(rgb).all() and torch.isfinite(alpha).all()
                and torch.isfinite(fields).all() and torch.isfinite(color_leaf).all()
                and ((alpha >= 0) & (alpha <= 1)).all()):
        raise ValueError('invalid feature attribution values')
    support = mask.to(rgb.dtype)
    f = torch.cat((support[..., None], fields.detach() * support[..., None]), -1)
    alpha = alpha.detach()
    chunks = []
    for start in range(0, f.shape[-1], 3):
        part = f[..., start:start+3]
        count = part.shape[-1]
        grad, = torch.autograd.grad(
            (rgb[..., :count] * part).sum(), color_leaf,
            retain_graph=retain_graph or start+count < f.shape[-1])
        if not bool(torch.isfinite(grad).all()) or not bool((grad[:, count:].abs() <= atol).all()):
            raise RuntimeError('invalid RGB feature gradient or channel coupling')
        g = grad[:, :count].detach()
        expected = (alpha[..., None] * part).sum((0, 1))
        bound = (alpha[..., None] * part.abs()).sum((0, 1))
        if not bool(((g.sum(0)-expected).abs() <= atol+rtol*bound).all()):
            raise RuntimeError('feature contributions disagree with alpha mass')
        chunks.append(g)
    out = torch.cat(chunks, 1)
    mass = out[:, 0]
    if not bool((mass >= -atol).all()):
        raise RuntimeError('negative feature support mass')
    mass = mass.clamp_min(0)
    # Weighted feature means must lie within observed feature extrema.
    lo = f[..., 1:].amin((0, 1))
    hi = f[..., 1:].amax((0, 1))
    tol = atol + rtol*mass[:, None]*torch.maximum(lo.abs(), hi.abs())
    values = out[:, 1:]
    if not bool(((values >= mass[:, None]*lo-tol) &
                 (values <= mass[:, None]*hi+tol)).all()):
        raise RuntimeError('feature contributions violate per-row bounds')
    return mass, values

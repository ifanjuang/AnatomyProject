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

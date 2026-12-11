"""7C.2: contribution-weighted row evidence and axial covariance diagnostic.

Uses direct feature gradients (same identity as contribution_weights.py).
Mass is in pixel-alpha units, not a probability or a visibility certificate.
Axial thickness is a linearized relative standard deviation, not true log Z
variance or a measured surface. Only the original source view is considered.
"""
import torch
from camera_contract import intrinsics
from adaptive_confidence import _rotation

MIN_MASS = .05
MIN_ADMITTED_SHARE = .98
MAX_RELATIVE_SIGMA = .05
MAX_MIXED_SPREAD = .075


def _render(g,c,focal,hw,backend):
    p,q,s,o=(g.mean_vectors[0],g.quaternions[0],g.singular_values[0],g.opacities[0].reshape(-1))
    h,w=hw
    K=torch.as_tensor(intrinsics(focal,hw),device=p.device,dtype=p.dtype)
    K[:2,2]+=.5
    return backend(p,q,s,o,c,torch.eye(4,device=p.device,dtype=p.dtype)[None],K[None],w,h,
        render_mode='RGB',near_plane=1e-6,packed=True,rasterize_mode='classic')[:2]


@torch.no_grad()
def relative_sigma(g,chunk=65536):
    p,q,s=g.mean_vectors[0],g.quaternions[0],g.singular_values[0]
    result=torch.empty_like(p[:,2])
    for i in range(0,len(p),chunk):
        sl=slice(i,i+chunk)
        result[sl]=(_rotation(q[sl])[:,2,:]*s[sl]).norm(dim=1)/p[sl,2]
    if not bool(torch.isfinite(result).all()&(result>=0).all()):raise ValueError('invalid axial sigma')
    return result


@torch.no_grad()
def thickness(g,m,focal,hw,backend):
    sigma=relative_sigma(g); colors=torch.stack((sigma.square(),torch.zeros_like(sigma),torch.zeros_like(sigma)),1)
    rgb,a=_render(g,colors,focal,hw,backend);a=a[0,...,0];v=rgb[0,...,0]
    if not bool(torch.isfinite(v).all()&torch.isfinite(a).all()&(v>=-1e-7).all()) or not torch.allclose(a,m['alpha'],rtol=2e-3,atol=2e-4):
        raise ValueError('axial feature raster contract failed')
    rms=(v.clamp_min(0)/a.clamp_min(1e-6)).sqrt()
    rms=torch.where(a>1e-6,rms,float('nan'))
    mixed=(rms.square()+m['log_std'].square()).sqrt()
    return dict(m,axial_sigma_relative_rms=rms,mixed_spread_proxy=mixed,
        support=m['support']&(rms<=MAX_RELATIVE_SIGMA)&(mixed<=MAX_MIXED_SPREAD))


def masses(g,mask,focal,hw,backend):
    """One backward pass for total and admitted mass; gradients w.r.t. features only."""
    p=g.mean_vectors[0]
    if mask.shape!=tuple(hw) or mask.dtype!=torch.bool or mask.device!=p.device:raise ValueError('invalid row visibility mask')
    with torch.enable_grad():
        colors=torch.zeros_like(p,requires_grad=True)
        rgb,alpha=_render(g,colors,focal,hw,backend)
        if rgb.shape!=(1,*hw,3) or alpha.shape!=(1,*hw,1):raise ValueError('invalid contribution raster shape')
        a=alpha[0,...,0].detach()
        if not bool(torch.isfinite(rgb).all()&torch.isfinite(a).all()&(a>=0).all()&(a<=1.00001).all()):raise ValueError('invalid contribution raster')
        grad,=torch.autograd.grad(rgb[...,0].sum()+(rgb[0,...,1]*mask).sum(),colors)
    total,admitted,unused=grad.detach().unbind(1)
    if not bool(torch.isfinite(grad).all()&(total>=-1e-5).all()&(admitted>=-1e-5).all()&(admitted<=total+1e-4).all()&(unused.abs()<=1e-5).all()):raise ValueError('invalid row contribution gradients')
    for x,y in ((total.sum(),a.sum()),(admitted.sum(),(a*mask).sum())):
        if not torch.isclose(x,y,rtol=2e-3,atol=1e-4):raise ValueError('row contribution mass mismatch')
    total=total.clamp_min(0);admitted=admitted.clamp_min(0)
    share=torch.where(total>0,(admitted/total.clamp_min(1e-20)).clamp(0,1),0.)
    sigma=relative_sigma(g)
    allowed=(total>=MIN_MASS)&(share>=MIN_ADMITTED_SHARE)&(sigma<=MAX_RELATIVE_SIGMA)
    return dict(total_mass=total,admitted_mass=admitted,admitted_share=share,relative_sigma=sigma,allowed=allowed)


def probe(backend,device):
    from multisource_job import G
    p=torch.tensor([[[0.,0.,1.],[0.,0.,2.],[0.,0.,4.]]],device=device)
    q=torch.tensor([[[1.,0.,0.,0.]]*3],device=device);s=p[...,2:3].expand_as(p).contiguous()*.1
    o=torch.tensor([[.6,.7,.9]],device=device);g=G(p,s,q,torch.zeros_like(p),o)
    mask=torch.zeros((3,3),dtype=torch.bool,device=device);mask[1,1]=True
    result=masses(g,mask,10.,(3,3),backend)
    expected=p.new_tensor([.6,.4*.7,.4*.3*.9])
    if not torch.allclose(result['admitted_mass'],expected,rtol=2e-3,atol=2e-4):raise RuntimeError('analytic row visibility probe failed')
    return dict(status='passed',expected=expected.tolist(),measured=result['admitted_mass'].tolist())

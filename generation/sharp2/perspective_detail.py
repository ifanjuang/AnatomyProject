"""Bounded local raster zoom and exact linear-feature attribution.

The camera is unchanged; only the raster grid and crop origin change. Lost mass
is an association with a coverage deficit, not proof that a row caused a crack.
"""
import math
import numpy as np
import torch
from scipy.ndimage import label, find_objects


def crop_grid(pilot_hw, detail_hw, box, *, padding=4, max_pixels=1_000_000):
    """Box in pilot pixel-edge coordinates -> padded detail raster box."""
    h,w=pilot_hw; H,W=detail_hw;y,x,Y,X=box
    if not (0<=y<Y<=h and 0<=x<X<=w and padding>=0 and max_pixels>0):
        raise ValueError('invalid detail crop')
    y=max(0,math.floor((y-padding)*H/h));Y=min(H,math.ceil((Y+padding)*H/h))
    x=max(0,math.floor((x-padding)*W/w));X=min(W,math.ceil((X+padding)*W/w))
    if (Y-y)*(X-x)>max_pixels:return None
    return y,x,Y,X


def regions(mask, *, limit=2):
    if mask.ndim!=2 or mask.dtype!=np.bool_ or limit<0:raise ValueError('invalid suspect mask')
    comp,n=label(mask)
    if not n:return []
    counts=np.bincount(comp.ravel());objects=find_objects(comp)
    order=sorted(range(1,n+1),key=lambda j:(-int(counts[j]),j))[:limit]
    return [dict(box=[objects[j-1][0].start,objects[j-1][1].start,objects[j-1][0].stop,objects[j-1][1].stop],pixels=int(counts[j])) for j in order]


def contribution(g,V,K,hw,mask,backend):
    """Masked pixel-alpha mass by stable row id, under arbitrary validated view."""
    p,q,s,o=(g.mean_vectors[0],g.quaternions[0],g.singular_values[0],g.opacities[0].reshape(-1))
    h,w=hw
    if mask.shape!=(h,w) or mask.dtype!=torch.bool or mask.device!=p.device:raise ValueError('invalid contribution mask')
    with torch.enable_grad():
        c=torch.zeros_like(p,requires_grad=True)
        rgb,alpha,_=backend(p.detach(),q.detach(),s.detach(),o.detach(),c,V[None],K[None],w,h,
            render_mode='RGB',near_plane=1e-6,packed=True,rasterize_mode='classic')
        if rgb.shape!=(1,h,w,3) or alpha.shape!=(1,h,w,1):raise ValueError('invalid detail raster shape')
        grad,=torch.autograd.grad((rgb[0,...,0]*mask).sum(),c)
    mass=grad[:,0].detach();expected=(alpha[0,...,0].detach()*mask).sum()
    if not bool(torch.isfinite(grad).all()&(mass>=-1e-5).all()&(grad[:,1:].abs()<=1e-5).all()):raise ValueError('invalid detail contribution')
    if not torch.isclose(mass.sum(),expected,rtol=2e-3,atol=1e-4):raise ValueError('detail contribution mass mismatch')
    return mass.clamp_min(0)


def attribute(before,after,V,K,hw,mask,backend):
    if not bool(mask.any()):return dict(status='no_interior_loss'),None
    a=contribution(before,V,K,hw,mask,backend);b=contribution(after,V,K,hw,mask,backend)
    if a.shape!=b.shape:raise ValueError('row identity mismatch')
    delta=a-b;selected=(a>0)|(b>0);ids=torch.where(selected)[0]
    changed=(before.mean_vectors[0]!=after.mean_vectors[0]).any(-1)|(before.singular_values[0]!=after.singular_values[0]).any(-1)|(before.quaternions[0]!=after.quaternions[0]).any(-1)
    positive=delta.clamp_min(0);total=float(positive.sum())
    report=dict(status='diagnostic_only',rows=int(selected.sum()),positive_mass_loss=total,net_mass_loss=float(delta.sum()),
        changed_row_positive_mass_loss=float(positive[changed].sum()),role='mass difference on frozen suspect pixels, not causal proof')
    data=dict(row_id=ids.cpu().numpy(),reference_mass=a[ids].cpu().numpy(),candidate_mass=b[ids].cpu().numpy(),changed=changed[ids].cpu().numpy())
    return report,data

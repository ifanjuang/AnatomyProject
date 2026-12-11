"""Multiscale native-grid turning-angle diagnostic, never a smoothing operator.

Only chains of plausible, same-layer native edges are compared. A boundary or
unknown edge breaks the chain. Angle is a 3D chord-turn proxy, not a measured
principal curvature or a dihedral angle. Scales are native-grid strides.
"""
import math
import numpy as np
import torch

STRIDES=(1,2,4)
MIN_FEATURE_ANGLE=5.
LOSS_FRACTION=.25


@torch.no_grad()
def audit(before,after,grid,edge_class,*,chunk=65536):
    p=before.mean_vectors[0];q=after.mean_vectors[0];n=len(p)
    if len(grid)!=3 or any(type(x) is not int or x<1 for x in grid) or math.prod(grid)!=n or p.shape!=(n,3) or q.shape!=p.shape or q.device!=p.device:
        raise ValueError('invalid relief grid')
    if chunk<1 or edge_class.shape!=(n,2) or not bool(torch.isfinite(p).all() and torch.isfinite(q).all()):raise ValueError('invalid relief inputs')
    ec=edge_class.to(p.device);_,h,w=grid
    # [row, right/down chain, stride index]. NaN is unknown, not flat.
    old=torch.full((n,2,len(STRIDES)),float('nan'),dtype=torch.float32)
    new=torch.full_like(old,float('nan'))
    def angle(x,a,b,c):
        u=x[b]-x[a];v=x[c]-x[b];l=u.norm(dim=-1);r=v.norm(dim=-1)
        ok=(l>1e-10)&(r>1e-10)
        # atan2 is stable for both flat and near-reversal chords.
        t=torch.rad2deg(torch.atan2(torch.linalg.cross(u,v).norm(dim=-1),(u*v).sum(-1)))
        return torch.where(ok,t,float('nan'))
    for i in range(0,n,chunk):
        ids=torch.arange(i,min(i+chunk,n),device=p.device);pix=ids%(h*w)
        for axis,(step,coord,lim) in enumerate(((1,pix%w,w),(w,pix//w,h))):
            for k,s in enumerate(STRIDES):
                b=ids[(coord>=s)&(coord<lim-s)];a=b-s*step;c=b+s*step
                if not len(b):continue
                valid=torch.ones_like(b,dtype=torch.bool)
                for j in range(2*s):valid &= ec[a+j*step,axis]==5
                a,b,c=a[valid],b[valid],c[valid]
                if not len(b):continue
                old[b.cpu(),axis,k]=angle(p,a,b,c).cpu()
                new[b.cpu(),axis,k]=angle(q,a,b,c).cpu()
    known=torch.isfinite(old)&torch.isfinite(new);features=known&(old>=MIN_FEATURE_ANGLE)
    loss=features&(new<old*(1-LOSS_FRACTION));gain=known&(new>old+MIN_FEATURE_ANGLE)
    bands={}
    for k,s in enumerate(STRIDES):
        ok=known[:,:,k];f=features[:,:,k];r=(new[:,:,k][f]/old[:,:,k][f]).numpy()
        bands[str(s)]=dict(comparable=int(ok.sum()),native_features=int(f.sum()),
            reduced_features=int(loss[:,:,k].sum()),increased_turns=int(gain[:,:,k].sum()),
            feature_angle_ratio_median=float(np.median(r)) if len(r) else None,
            feature_angle_ratio_p05=float(np.quantile(r,.05)) if len(r) else None)
    report=dict(status='diagnostic_only',role='3D same-layer chord turning-angle proxy, not principal curvature or measured crease',
        independent_view_validated=False,strides=list(STRIDES),minimum_native_turn_deg=MIN_FEATURE_ANGLE,
        reduction_fraction=LOSS_FRACTION,bands=bands)
    maps=dict(relief_native_turn_deg=old.numpy(),relief_candidate_turn_deg=new.numpy(),relief_reduced=loss.numpy(),relief_increased=gain.numpy())
    return report,maps

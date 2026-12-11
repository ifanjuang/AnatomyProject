"""Diagnostic log-Z correction on the reference image grid.
No extrapolation to occluded 3D points or across unsupported edges.
Derivatives are with respect to integer pixel coordinates, not metric XYZ.
"""
import torch

@torch.no_grad()
def build(reference,result,admission,jump=.08,*,human=None):
    if reference.ndim!=2 or any(x.shape!=reference.shape or x.dtype!=reference.dtype or x.device!=reference.device for x in (result,admission)):
        raise ValueError('unaligned deformation inputs')
    if not bool((torch.isfinite(admission)&(admission>=0)&(admission<=1)).all()):raise ValueError('invalid admission')
    valid=torch.isfinite(reference)&(reference>0)&torch.isfinite(result)&(result>0)&(admission>0)
    a=torch.where(valid,reference,1.).log();b=torch.where(valid,result,1.).log();d=b-a
    x=valid[:,1:]&valid[:,:-1]&((a[:,1:]-a[:,:-1]).abs()<jump)&((b[:,1:]-b[:,:-1]).abs()<jump)
    y=valid[1:]&valid[:-1]&((a[1:]-a[:-1]).abs()<jump)&((b[1:]-b[:-1]).abs()<jump)
    if human is not None:
        if human.shape!=reference.shape or human.device!=reference.device or human.dtype!=reference.dtype:raise ValueError('unaligned human depth')
        hv=torch.isfinite(human)&(human>0);hl=torch.where(hv,human,1.).log()
        x=x&hv[:,1:]&hv[:,:-1]&((hl[:,1:]-hl[:,:-1]).abs()<jump)
        y=y&hv[1:]&hv[:-1]&((hl[1:]-hl[:-1]).abs()<jump)
    gx=torch.full_like(d,float('nan'));gy=torch.full_like(d,float('nan'))
    gx[:,1:-1]=torch.where(x[:,1:]&x[:,:-1],(d[:,2:]-d[:,:-2])*.5,float('nan'))
    gy[1:-1]=torch.where(y[1:]&y[:-1],(d[2:]-d[:-2])*.5,float('nan'))
    return dict(delta_log_z=torch.where(valid,d,float('nan')),delta_du=gx,delta_dv=gy,deformation_valid=valid)

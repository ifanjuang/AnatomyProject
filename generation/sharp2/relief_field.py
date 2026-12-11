"""Directional regularisation of correction, never smoothing native positions.

Raster Z is a contribution-weighted proxy. Chord angles and conservative
same-surface edge evidence are heuristic, not principal curvature estimates.
Falloff uses bounded graph distance in local projected-cell units; no diffusion
through cuts or unknown observations.
"""
import math
import torch
import torch.nn.functional as F


def _shift(x, dy, dx, fill):
    h,w=x.shape[:2]
    result=torch.full_like(x,fill)
    y0,y1=max(0,-dy),min(h,h-dy); x0,x1=max(0,-dx),min(w,w-dx)
    if y0<y1 and x0<x1:result[y0:y1,x0:x1]=x[y0+dy:y1+dy,x0+dx:x1+dx]
    return result


@torch.no_grad()
def weights(reference, target, K, active):
    if reference.ndim != 2 or min(reference.shape)<2 or target.shape!=reference.shape or active.shape!=reference.shape or active.dtype!=torch.bool:
        raise ValueError('invalid relief grid')
    if any(v.device!=reference.device for v in (target,K,active)) or K.shape!=(3,3) or target.dtype!=reference.dtype or K.dtype!=reference.dtype:
        raise ValueError('unaligned relief inputs')
    if not bool(torch.isfinite(K).all()&(K.diag()[:2]>0).all()&(K[2]==K.new_tensor([0,0,1])).all()&(K[1,0]==0)):
        raise ValueError('invalid relief camera')
    valid=active&torch.isfinite(reference)&(reference>0)&torch.isfinite(target)&(target>0)
    h,w=reference.shape
    z=torch.where(valid,reference,1.); t=torch.where(valid,target,1.)
    y=(torch.arange(h,device=z.device,dtype=z.dtype)[:,None]-K[1,2])/K[1,1]
    x=(torch.arange(w,device=z.device,dtype=z.dtype)[None,:]-K[0,2]-K[0,1]*y)/K[0,0]
    ray=torch.stack((x,y.expand_as(x),torch.ones_like(x)),dim=-1); p=ray*z[...,None]
    if not bool(torch.isfinite(p).all()):raise ValueError('invalid reconstructed raster points')
    def edges(a,b):
        za,zb=z[a],z[b]; delta=p[a]-p[b]
        # One pixel's actual ray spacing, not a percent of camera distance.
        pitch=(ray[a]-ray[b]).norm(dim=-1)*torch.sqrt(za*zb)
        # Steep is ambiguous. 4x pitch is a conservative cut, not an occlusion proof.
        safe=valid[a]&valid[b]&((za.log()-zb.log()).abs()<.08)&((t[a].log()-t[b].log()).abs()<.08)&((za-zb).abs()<=4*pitch.clamp_min(1e-12))
        cost=(delta.norm(dim=-1)/pitch.clamp_min(1e-12)).clamp(1,4)
        return safe,cost
    l,r=(slice(None),slice(None,-1)),(slice(None),slice(1,None))
    u,d=(slice(None,-1),slice(None)),(slice(1,None),slice(None))
    ex,cx=edges(l,r);ey,cy=edges(u,d)
    features=[]
    for axis,edge in ((1,ex),(0,ey)):
        forward=F.pad(edge,(0,1,0,0) if axis==1 else (0,0,0,1),value=False)
        feature=torch.zeros_like(z)
        for stride in (1,2,4):
            dy,dx=(stride,0) if axis==0 else (0,stride)
            known=valid.clone()
            for i in range(-stride,stride):
                known &= _shift(forward,i if axis==0 else 0,i if axis==1 else 0,False)
            a=p-_shift(p,-dy,-dx,0.);b=_shift(p,dy,dx,0.)-p
            nonzero=(a.norm(dim=-1)>1e-12)&(b.norm(dim=-1)>1e-12)
            angle=torch.rad2deg(torch.atan2(torch.linalg.cross(a,b).norm(dim=-1),(a*b).sum(-1)))
            score=((angle-5.)/20.).clamp(0,1);score=score.square()*(3-2*score)
            feature=torch.maximum(feature,torch.where(known&nonzero,score,0.))
        features.append(feature)
    fx,fy=features
    # Suppress cross-crease diffusion only in the axis where a turn was found.
    wx=torch.where(ex,(1-.9*torch.maximum(fx[l],fx[r]))/cx.square(),0.)
    wy=torch.where(ey,(1-.9*torch.maximum(fy[u],fy[d]))/cy.square(),0.)
    feature=torch.maximum(fx,fy)
    return dict(edge_x=ex,edge_y=ey,cost_x=cx,cost_y=cy,weight_x=wx,weight_y=wy,feature=feature,
        report=dict(role='multiscale 3D chord proxy on reference raster, not measured curvature',strides=[1,2,4],
            turn_start_degrees=5.,turn_full_degrees=25.,steep_pitch_ratio=4.,
            directional_edges=[int(ex.sum()),int(ey.sum())],feature_pixels=int((feature>0).sum())))


@torch.no_grad()
def graph_falloff(active,ex,ey,cx,cy,*,feature=None,seeds=None,boundaries=True):
    """Smoothstep of truncated weighted graph distance. Bounded 8 relaxations.

    Cut edges cannot propagate attenuation; radius grows near stronger turns.
    A separate local retry may seed only implicated source pixels.
    """
    if active.dtype!=torch.bool or active.ndim!=2 or ex.shape!=active[:,:-1].shape or ey.shape!=active[:-1].shape or cx.shape!=ex.shape or cy.shape!=ey.shape:
        raise ValueError('invalid falloff graph')
    if any(v.device!=active.device for v in (ex,ey,cx,cy)) or ex.dtype!=torch.bool or ey.dtype!=torch.bool or cx.dtype not in (torch.float32,torch.float64) or cy.dtype!=cx.dtype or not bool(torch.isfinite(cx).all()&torch.isfinite(cy).all()&(cx>=1).all()&(cy>=1).all()):raise ValueError('invalid falloff edge cost')
    if bool((ex&~(active[:,:-1]&active[:,1:])).any()|(ey&~(active[:-1]&active[1:])).any()):raise ValueError('edge crosses unsupported pixel')
    if seeds is not None and (seeds.shape!=active.shape or seeds.dtype!=torch.bool or seeds.device!=active.device):raise ValueError('invalid retry seeds')
    feature=torch.zeros_like(active,dtype=cx.dtype) if feature is None else feature
    if feature.shape!=active.shape or feature.device!=active.device or feature.dtype!=cx.dtype or not bool(torch.isfinite(feature).all()&(feature>=0).all()&(feature<=1).all()):raise ValueError('invalid feature')
    blocked=torch.zeros_like(active)
    if boundaries:
        blocked[:, :-1]|=~ex;blocked[:,1:]|=~ex
        blocked[:-1]|=~ey;blocked[1:]|=~ey
        blocked[[0,-1],:]=True;blocked[:,[0,-1]]=True
    if seeds is not None:blocked|=seeds
    dist=torch.where(blocked&active,0.,8.).to(cx.dtype)
    for _ in range(8):
        h1=torch.where(ex,dist[:,1:]+cx,8.);h2=torch.where(ex,dist[:,:-1]+cx,8.)
        v1=torch.where(ey,dist[1:]+cy,8.);v2=torch.where(ey,dist[:-1]+cy,8.)
        dist=torch.minimum(dist,torch.minimum(torch.minimum(F.pad(h1,(0,1),value=8.),F.pad(h2,(1,0),value=8.)),
            torch.minimum(F.pad(v1,(0,0,0,1),value=8.),F.pad(v2,(0,0,1,0),value=8.))))
    s=(dist/(4.+4.*feature)).clamp(0,1)
    return torch.where(active,s*s*(3-2*s),0.)

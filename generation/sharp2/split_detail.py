"""Appearance-only residual structure and corroborated geometric normals.
No inferred displacement from RGB; all proposals remain subject to footprint
and raster checks. Scales are evaluation-raster pixels, not metric wavelengths.
"""
import math
import numpy as np
import torch
import torch.nn.functional as F
from topology_moments import covariances

@torch.no_grad()
def residual_tensors(target, rendered, mask):
    if target.shape!=rendered.shape or target.ndim!=3 or target.shape[-1]!=3 or mask.shape!=target.shape[:2] or mask.dtype!=torch.bool:
        raise ValueError('invalid residual raster')
    if not bool(torch.isfinite(target).all() & torch.isfinite(rendered).all()):raise ValueError('nonfinite residual')
    x=(target-rendered).permute(2,0,1)[None]
    result=[]
    for r in (1,2,4):
        if min(mask.shape)<6*r+1:continue
        # Centered differences on a scale-matched local residual average.
        a=F.avg_pool2d(x,2*r+1,1,r,count_include_pad=False)
        dx=(a[:,:,:,2*r:]-a[:,:,:,:-2*r])/(2*r)
        dy=(a[:,:,2*r:,:]-a[:,:,:-2*r,:])/(2*r)
        dx=dx[:,:,r:-r,:];dy=dy[:,:,:,r:-r]
        e=torch.stack((dx.square().mean(1), (dx*dy).mean(1),dy.square().mean(1)),1)
        e=F.pad(e,(r,r,r,r));e=F.avg_pool2d(e,2*r+1,1,r,count_include_pad=False)[0]
        # All derivative, smoothing and tensor supports must be foreground.
        k=6*r+1
        valid=F.avg_pool2d(mask[None,None].to(x.dtype),k,1,3*r,count_include_pad=True)[0,0]>=1.
        result.append((r,e,valid))
    return result

@torch.no_grad()
def appearance_plan(state, indices, normals, K, tensors, *, fraction=.5):
    """Return a tangent direction when directional residual is resolved.
    Score = projected variance times directional residual-gradient energy.
    This is not a SAD-GS wavelength estimate or a curvature measure.
    """
    if not tensors:return [None]*len(indices)
    ids=np.asarray(indices,dtype=np.intp);n=np.asarray(normals,dtype=np.float64)
    if not len(ids):return []
    C=covariances(state['scales'][ids],state['quats'][ids]);P=np.eye(3)-n[:,:,None]*n[:,None,:]
    _,U=np.linalg.eigh(P@C@P);a=U[:,:,-1];b=np.cross(n,a);b/=np.linalg.norm(b,axis=1)[:,None]
    dirs=np.stack((a,b,(a+b)/np.sqrt(2),(a-b)/np.sqrt(2)),axis=1)
    solved=np.linalg.solve(C,dirs.transpose(0,2,1)).transpose(0,2,1)
    sigma=1/np.sqrt((dirs*solved).sum(-1))
    device=tensors[0][1].device;dtype=tensors[0][1].dtype
    def ten(x):return torch.as_tensor(x,device=device,dtype=dtype)
    p=ten(state['means'][ids]);K=ten(K);v=ten(dirs*sigma[...,None]);z=p[:,2]
    uv=(p[:,:2]@K[:2,:2].T)/z[:,None]+K[:2,2]
    # Jacobian of the perspective projection applied to one sigma in 3D.
    projected=(v[:,:,:2]-p[:,None,:2]/z[:,None,None]*v[:,:,2:])*1/z[:,None,None]
    projected=projected@K[:2,:2].T
    span=projected.norm(dim=-1)
    h,w=tensors[0][2].shape
    ij=uv.round().long();inside=torch.isfinite(uv).all(1)&(z>0)&(ij[:,0]>=0)&(ij[:,0]<w)&(ij[:,1]>=0)&(ij[:,1]<h)
    xx=ij[:,0].clamp(0,w-1);yy=ij[:,1].clamp(0,h-1)
    scores=torch.zeros_like(span)
    for r,e,valid in tensors:
        xxg,xyg,yyg=e[:,yy,xx];dx,dy=projected.unbind(-1)
        score=(xxg[:,None]*dx.square()+2*xyg[:,None]*dx*dy+yyg[:,None]*dy.square()).clamp_min(0)
        eligible=inside[:,None]&valid[yy,xx][:,None]&(span>=r)
        scores=torch.maximum(scores,torch.where(eligible,score,0.))
    scores=scores.cpu().numpy();result=[]
    for j,row in enumerate(scores):
        k=int(np.argmax(row)); second=float(np.partition(row,-2)[-2])
        # Strong anisotropic signal only. Default placement otherwise.
        if row[k]<1e-5 or row[k]<1.20*max(second,1e-12):result.append(None)
        else:result.append((dirs[j,k].copy(),float(fraction)))
    return result

@torch.no_grad()
def corroborate(depth_obs, external_obs, *, angle=15., weight=.25):
    """External normals are an optional corroborating cue, never geometry alone.
    Align axis sign only for covariance orientation; preserve raw vectors separately.
    """
    n=depth_obs['normals'];e=external_obs['normals'];dot=(n*e).sum(-1)
    good=depth_obs['valid']&depth_obs['normal_valid']&external_obs['valid']&external_obs['normal_valid']&torch.isfinite(dot)&(dot.abs()>=math.cos(math.radians(angle)))
    e=torch.where((dot<0)[:,None],-e,e)
    blend=(1-weight)*n+weight*e
    blend=blend/blend.norm(dim=-1,keepdim=True).clamp_min(1e-8)
    return torch.where(good[:,None],blend,n),good

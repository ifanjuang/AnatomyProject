"""Experimental camera-ray residual correction; no assumed SHARP layer ordering."""
import numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter
from camera_contract import intrinsics


def normal_confidence(depth, normals, focal, sigma=2.):
    d=np.asarray(depth,dtype=np.float64); n=np.array(normals,dtype=np.float64,copy=True)
    if d.ndim!=2 or min(d.shape)<3 or n.shape!=(*d.shape,3): raise ValueError('invalid normal contract')
    y,x=np.indices(d.shape); h,w=d.shape
    k=intrinsics(focal,d.shape)
    rays=np.stack((x,y,np.ones_like(x)),-1)@np.linalg.inv(k).T
    p=rays*d[...,None]
    dx=np.gradient(p,axis=1); dy=np.gradient(p,axis=0); q=np.cross(dx,dy)
    norm=np.linalg.norm(q,axis=-1); nn=np.linalg.norm(n,axis=-1)
    valid=np.isfinite(q).all(-1)&np.isfinite(n).all(-1)&(norm>1e-12)&(nn>1e-12)&(d>0)
    # Compare averaged unit vectors at a common scale, not raw HD derivatives.
    for vectors,length in ((q,norm),(n,nn)):
        unit=np.divide(vectors,length[...,None],out=np.zeros_like(vectors),where=valid[...,None])
        vectors[:]=np.stack([gaussian_filter(unit[...,i],sigma) for i in range(3)],-1)
    norm=np.linalg.norm(q,axis=-1); nn=np.linalg.norm(n,axis=-1)
    valid &= (norm>1e-12)&(nn>1e-12)
    dot=np.zeros_like(d); dot[valid]=np.abs(np.sum(q[valid]*n[valid],axis=-1)/(norm[valid]*nn[valid]))
    score=np.exp(-np.square(np.arccos(np.clip(dot,0,1))/np.deg2rad(30)))
    den=gaussian_filter(valid.astype(float),sigma)
    return np.where(valid,gaussian_filter(score*valid,sigma)/np.maximum(den,1e-8),1).astype(np.float32)


def ray_factors(xyz, reference, target, focal, strength=.5):
    """Only visible-surface candidates; positive common ray scale preserves projection.
    No inferred layer IDs; hidden centers remain unchanged unless order protection requires taper.
    """
    p=np.asarray(xyz); r=np.asarray(reference); t=np.asarray(target)
    if p.ndim!=2 or p.shape[1]!=3 or r.ndim!=2 or r.shape!=t.shape or not 0<=strength<=1: raise ValueError('invalid ray correction contract')
    h,w=r.shape; z=p[:,2]; good=np.isfinite(p).all(1)&(z>0)
    k=intrinsics(focal,r.shape)
    safe=np.where(good,z,1); xy=np.where(good[:,None],p[:,:2],0)/safe[:,None]
    uv=xy@k[:2,:2].T+k[:2,2]; u=np.where(good,uv[:,0],-1); v=np.where(good,uv[:,1],-1)
    valid=np.isfinite(r)&np.isfinite(t)&(r>0)&(t>0)
    coords=[v,u]; support=map_coordinates(valid.astype(float),coords,order=1,mode='constant',cval=0)
    def sample(a): return map_coordinates(np.where(valid,a,0).astype(float),coords,order=1,mode='constant',cval=0)/np.maximum(support,1e-8)
    a,b=sample(r),sample(t); good &= support>.999
    # Smooth bounded correction as function of log depth offset. Its derivative
    # is bounded below 1, so same-ray depth ordering is preserved.
    delta=np.zeros(len(p)); delta[good]=np.clip(np.log(b[good]/a[good]),-.12,.12)
    offset=np.zeros(len(p)); offset[good]=np.log(z[good]/a[good]); weight=np.exp(-.5*(offset/.15)**2)
    return np.exp(strength*delta*weight).astype(np.float32)


def apply(g, reference, target, focal, strength=.5):
    import torch
    from dataclasses import replace
    factors=ray_factors(g.mean_vectors[0].detach().float().cpu().numpy(),reference,target,focal,strength)
    f=torch.as_tensor(factors,device=g.mean_vectors.device,dtype=g.mean_vectors.dtype)[None,:,None]
    fields=dict(mean_vectors=g.mean_vectors*f,singular_values=g.singular_values*f)
    return g._replace(**fields) if hasattr(g,'_replace') else replace(g,**fields)

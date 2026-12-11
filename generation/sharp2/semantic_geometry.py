"""Conservative normal-guided metric depth correction, CPU, centered pinhole."""
import numpy as np
from scene_maps import analyze

def refine(depth, focal, normals=None, uncertainty=None, boundaries=None, strength=.35, maps=None):
    d=np.asarray(depth,dtype=np.float32); h,w=d.shape
    if not 0<=strength<=1: raise ValueError('Invalid strength')
    maps=analyze(d,focal) if maps is None else maps; valid=maps['valid']; edge=maps['depth_edges'].copy()
    if boundaries is not None:
        if boundaries.shape!=d.shape: raise ValueError('Boundary shape mismatch')
        edge |= boundaries.astype(bool)
    if normals is None: return d.copy(), {'corrected_fraction':0.,'max_relative_change':0.}
    n=np.asarray(normals,dtype=np.float32).copy()
    if n.shape!=(h,w,3): raise ValueError('Normal shape mismatch')
    norm=np.linalg.norm(n,axis=-1); n/=np.maximum(norm[...,None],1e-8); n[n[...,2]<0]*=-1
    agreement=np.sum(n*maps['normals'],axis=-1)
    good=valid&~edge&np.isfinite(agreement)&(agreement>.8)&(norm>.1)&(maps['neighbor_support']>=3)
    if uncertainty is not None:
        if uncertainty.shape!=d.shape: raise ValueError('Uncertainty shape mismatch')
        good &= np.isfinite(uncertainty)&(uncertainty<.2)
    y,x=np.mgrid[:h,:w]; rays=np.stack(((x-(w-1)/2)/focal,(y-(h-1)/2)/focal,np.ones_like(x)),axis=-1).astype(np.float32)
    dot=np.sum(n*rays,axis=-1); good &= dot>.2
    total=np.zeros_like(d); count=np.zeros_like(d)
    for axis in (0,1):
        for shift in (-1,1):
            other=np.roll(d,shift,axis); ray=np.roll(rays,shift,axis=axis)
            ok=good&np.roll(good,shift,axis)&(np.abs(other-d)<.03*d)
            sl=[slice(None),slice(None)]; sl[axis]=0 if shift==1 else -1; ok[tuple(sl)]=False
            target=other*np.sum(n*ray,axis=-1)/np.maximum(dot,.2)
            ok &= np.isfinite(target)&(np.abs(target-d)<.03*d)
            total+=np.where(ok,target,0); count+=ok
    change=np.where(good&(count>=2),strength*(total/np.maximum(count,1)-d),0)
    change=np.clip(change,-.01*d,.01*d); change[~valid]=0
    out=d+change; rel=np.abs(change[valid]/d[valid]); return out,{'corrected_fraction':float(np.mean(change!=0)), 'max_relative_change':float(rel.max()) if rel.size else 0.}

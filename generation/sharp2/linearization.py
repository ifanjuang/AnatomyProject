"""Sampled non-affinity diagnostic; not a certified maximum or split decision."""
import numpy as np
from scipy.spatial.transform import Rotation

def inspect(warp, xyz, scales, quaternions, strength=.5, radius=2., chunk=8192):
    p,s,q=map(lambda a:np.asarray(a,dtype=float),(xyz,scales,quaternions))
    if p.ndim!=2 or p.shape[1]!=3 or s.shape!=p.shape or q.shape!=(len(p),4): raise ValueError('invalid shapes')
    if not 0<=strength<=1 or not np.isfinite(radius) or radius<=0 or not isinstance(chunk,int) or chunk<1: raise ValueError('invalid settings')
    errors=np.full((len(p),3),np.nan)
    for start in range(0,len(p),chunk):
        x,a,b=p[start:start+chunk],s[start:start+chunk],q[start:start+chunk]
        ok=np.isfinite(x).all(1)&(x[:,2]>0)&np.isfinite(a).all(1)&(a>0).all(1)&np.isfinite(b).all(1)&(np.linalg.norm(b,axis=1)>1e-12)
        ids=np.flatnonzero(ok); x,a,b=x[ids],a[ids],b[ids]
        if not len(ids): continue
        r=Rotation.from_quat(b[:,[1,2,3,0]]).as_matrix()
        offsets=(r*a[:,None,:]).transpose(0,2,1)*radius
        d=np.stack((offsets,-offsets),axis=2)
        samples=x[:,None,None,:]+d
        f,g,smooth=warp.differential(x,strength)
        j=f[:,None,None]*(np.eye(3)+x[:,:,None]*g[:,None,:])
        sf=warp.differential(samples.reshape(-1,3),strength)[0].reshape(-1,3,2)
        residual=samples*sf[...,None]-x[:,None,None,:]*f[:,None,None,None]-np.einsum('nij,nabj->nabi',j,d)
        e=np.linalg.norm(residual,axis=-1).max(2)
        valid=(samples[...,2]>0).all((1,2))&smooth
        errors[start+ids[valid]]=e[valid]
    return errors

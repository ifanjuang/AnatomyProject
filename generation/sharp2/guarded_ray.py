"""Shared raster confidence for ray warps; no inferred layer or visibility.
A common per-ray taper preserves the bounded warp's axial monotonicity.
"""
import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from camera_contract import intrinsics

class GuardedRay:
    def __init__(self, reference, target, focal, *, jump=.12, margin=4., axial_strain=None):
        r=np.asarray(reference,dtype=np.float32); t=np.asarray(target,dtype=np.float32)
        if r.ndim!=2 or r.shape!=t.shape or min(r.shape)<2 or not np.isfinite([jump,margin]).all() or min(jump,margin)<=0: raise ValueError('invalid raster contract')
        self.k=intrinsics(focal,r.shape)
        self.sigma=.15
        if axial_strain is not None and (not np.isfinite(axial_strain) or not 0<axial_strain<1): raise ValueError('invalid axial strain')
        self.cap=min(.12, axial_strain*self.sigma*np.sqrt(np.e)) if axial_strain is not None else .12
        valid=np.isfinite(r)&np.isfinite(t)&(r>0)&(t>0)
        self.valid=valid.astype(np.float32)
        self.r=np.where(valid,r,0); self.t=np.where(valid,t,0)
        edge=~valid.copy()
        for a in (r,t):
            log=np.zeros_like(a); np.log(a,out=log,where=valid)
            for axis in (0,1):
                x=[slice(None)]*2; y=x.copy(); x[axis]=slice(1,None); y[axis]=slice(None,-1); x,y=tuple(x),tuple(y)
                bad=(np.abs(log[x]-log[y])>jump)|~valid[x]|~valid[y]
                edge[x]|=bad; edge[y]|=bad
        edge[[0,-1],:]=True; edge[:,[0,-1]]=True
        w=np.minimum(distance_transform_edt(~edge)/margin,1).astype(np.float32)
        self.confidence=w*w*(3-2*w)
    def axial_bounds(self, strength=.5):
        """Bounds on d log(z_new)/d log(z), for a fixed image ray."""
        if not 0<=strength<=1: raise ValueError('invalid strength')
        b=strength*self.cap/(self.sigma*np.sqrt(np.e))
        return 1-b,1+b

    def differential(self, xyz, strength=.5, chunk=65536):
        """Factor and Cartesian gradient of log factor, using one bilinear field.

        At raster knots use the right cell derivative; mark nonsmooth knots
        and clipping boundaries for conservative covariance fallback.
        """
        p=np.asarray(xyz,dtype=float)
        if p.ndim!=2 or p.shape[1]!=3 or not 0<=strength<=1 or not isinstance(chunk,int) or chunk<1: raise ValueError('invalid warp contract')
        f=np.ones(len(p)); grad=np.zeros_like(p); smooth=np.ones(len(p),bool)
        h,w=self.r.shape
        for start in range(0,len(p),chunk):
            x=p[start:start+chunk]; ids=np.flatnonzero(np.isfinite(x).all(1)&(x[:,2]>0)); q=x[ids]
            uv=q[:,:2]/q[:,2,None]@self.k[:2,:2].T+self.k[:2,2]
            good=(uv[:,0]>=0)&(uv[:,0]<w-1)&(uv[:,1]>=0)&(uv[:,1]<h-1)
            ids=ids[good]; q=q[good]; uv=uv[good]
            ij=np.floor(uv).astype(int); i,j=ij.T; u,v=(uv-ij).T
            def sample(a):
                A,B,C,D=[a[y,x].astype(float) for y,x in ((j,i),(j,i+1),(j+1,i),(j+1,i+1))]
                return A*(1-u)*(1-v)+B*u*(1-v)+C*(1-u)*v+D*u*v, np.stack(((B-A)*(1-v)+(D-C)*v,(C-A)*(1-u)+(D-B)*u),1)
            support,ds=sample(self.valid); good=support>.999
            if not good.any(): continue
            def normalized(a):
                val,d=sample(a); val=val[good]/support[good]
                return val,(d[good]-val[:,None]*ds[good])/support[good,None]
            a,da=normalized(self.r); b,db=normalized(self.t); c,dc=sample(self.confidence); c=c[good]; dc=dc[good]
            q=q[good]; idx=start+ids[good]; z=q[:,2]
            raw=np.log(b/a); delta=np.clip(raw,-self.cap,self.cap); dd=(db/b[:,None]-da/a[:,None])*(np.abs(raw)<self.cap)[:,None]
            off=np.log(z/a); weight=np.exp(-.5*(off/self.sigma)**2)
            phi=strength*c*delta*weight
            duv=strength*weight[:,None]*(dc*delta[:,None]+c[:,None]*dd+(c*delta*off/self.sigma**2)[:,None]*da/a[:,None])
            xy=duv@self.k[:2,:2]/z[:,None]
            grad[idx,:2]=xy; grad[idx,2]=-(xy*q[:,:2]).sum(1)/z-strength*c*delta*weight*off/(self.sigma**2*z)
            f[idx]=np.exp(phi)
            # Bilinear derivatives need not agree across pixel knots. Only
            # reject nontrivial derivatives there; identity stays exact.
            knot=((u[good]<1e-8)|(v[good]<1e-8))
            smooth[idx]=~((knot&(np.linalg.norm(duv,axis=1)>1e-10))|np.isclose(np.abs(raw),self.cap,atol=1e-8,rtol=0)|(support[good]<1-1e-8))
        return f,grad,smooth

    def factors(self, xyz, strength=.5, chunk=65536):
        return self.differential(xyz,strength,chunk)[0].astype(np.float32)

def apply(g, reference, target, focal, strength=.5):
    import torch
    from dataclasses import replace
    if g.mean_vectors.ndim!=3 or g.mean_vectors.shape[0]!=1 or g.singular_values.shape!=g.mean_vectors.shape: raise ValueError('single Gaussian batch required')
    warp=GuardedRay(reference,target,focal)
    factors=warp.factors(g.mean_vectors[0].detach().float().cpu().numpy(),strength)
    f=torch.as_tensor(factors,device=g.mean_vectors.device,dtype=g.mean_vectors.dtype)[None,:,None]
    fields=dict(mean_vectors=g.mean_vectors*f,singular_values=g.singular_values*f)
    result=g._replace(**fields) if hasattr(g,'_replace') else replace(g,**fields)
    return result,{'method':'shared_raster_guard','count':len(factors),'changed':int(np.count_nonzero(factors!=1)),'min_factor':float(factors.min(initial=1)),'max_factor':float(factors.max(initial=1)),'raster_full_confidence_fraction':float(np.mean(warp.confidence==1))}

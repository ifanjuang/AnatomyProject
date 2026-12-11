"""Conservative projected footprint screening, not renderer visibility."""
import numpy as np
from scipy.ndimage import map_coordinates
from camera_contract import intrinsics, projection_jacobian


def inspect(xyz, covariance, depth, K, *, edge=.05, radius=2., batch=32768):
    p,c,d=map(np.asarray,(xyz,covariance,depth)); k=intrinsics(K)
    if p.ndim!=2 or p.shape[1]!=3 or c.shape!=(len(p),3,3) or d.ndim!=2 or min(d.shape)<1:
        raise ValueError('invalid footprint shapes')
    if not np.isfinite([edge,radius]).all() or edge<=0 or radius<=0 or not isinstance(batch,int) or batch<=0:
        raise ValueError('invalid settings')
    valid_depth=np.isfinite(d)&(d>0); safe_depth=np.where(valid_depth,d,0).astype(float); mask=valid_depth.astype(float)
    status=np.full(len(p), 'invalid', dtype='<U16'); spread=np.full(len(p),np.nan)
    angles=np.arange(8)*np.pi/4; unit=np.vstack(([0.,0.],radius*np.stack((np.cos(angles),np.sin(angles)),axis=1)))
    for start in range(0,len(p),batch):
        pp=p[start:start+batch]; cc=c[start:start+batch]
        ok=np.isfinite(pp).all(1)&(pp[:,2]>0)&np.isfinite(cc).all((1,2))&np.isclose(cc,cc.transpose(0,2,1),rtol=1e-5,atol=1e-12).all((1,2))
        ids=np.flatnonzero(ok); pp=pp[ids]; cc=cc[ids]
        positive=(np.linalg.eigvalsh(cc)>0).all(1); ids=ids[positive]; pp=pp[positive]; cc=cc[positive]
        if not len(ids): continue
        j=projection_jacobian(pp,k); cov=j@cc@j.transpose(0,2,1)
        e,v=np.linalg.eigh(cov); basis=v*np.sqrt(np.maximum(e,0))[:,None,:]
        uv=pp[:,:2]/pp[:,2,None]@k[:2,:2].T+k[:2,2]
        samples=uv[:,None,:]+np.einsum('nij,sj->nsi',basis,unit)
        coords=[samples[:,:,1],samples[:,:,0]]
        support=map_coordinates(mask,coords,order=1,mode='constant',cval=0)
        z=map_coordinates(safe_depth,coords,order=1,mode='constant',cval=0)/np.maximum(support,1e-12)
        good=(support>.999).all(1); idx=start+ids
        status[idx]='unsupported'; status[idx[good]]='continuous'
        s=np.ptp(np.log(np.maximum(z[good],1e-30)),axis=1); spread[idx[good]]=s
        status[idx[good][s>np.log1p(edge)]]='discontinuity'
    return status,spread

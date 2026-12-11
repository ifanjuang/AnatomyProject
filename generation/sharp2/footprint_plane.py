"""Opt-in perspective-aware footprint diagnostic; not visibility or a warp."""
import numpy as np
from scipy.ndimage import map_coordinates
from camera_contract import intrinsics, projection_jacobian


def inspect_planar(xyz, covariance, depth, K, *, tolerance=.025, radius=2., batch=2048, max_rings=8):
    p,c,d=map(np.asarray,(xyz,covariance,depth)); k=intrinsics(K)
    if p.ndim!=2 or p.shape[1]!=3 or c.shape!=(len(p),3,3) or d.ndim!=2 or min(d.shape)<1:
        raise ValueError('invalid shapes')
    if not np.isfinite([tolerance,radius]).all() or min(tolerance,radius)<=0 or not isinstance(batch,int) or batch<1 or not isinstance(max_rings,int) or not 1<=max_rings<=16:
        raise ValueError('invalid settings')
    valid=np.isfinite(d)&(d>0); inv=np.zeros(d.shape,float); np.divide(1.,d,out=inv,where=valid)
    mask=valid.astype(float); status=np.full(len(p),'invalid',dtype='<U16'); residual=np.full(len(p),np.nan)
    for start in range(0,len(p),batch):
        pp=p[start:start+batch]; cc=c[start:start+batch]
        ok=np.isfinite(pp).all(1)&(pp[:,2]>0)&np.isfinite(cc).all((1,2))&np.isclose(cc,cc.transpose(0,2,1),rtol=1e-5,atol=1e-12).all((1,2))
        ids=np.flatnonzero(ok); pp=pp[ids]; cc=cc[ids]
        good=(np.linalg.eigvalsh(cc)>0).all(1); ids=ids[good]; pp=pp[good]; cc=cc[good]
        if not len(ids): continue
        j=projection_jacobian(pp,k); cov=j@cc@j.transpose(0,2,1)
        finite=np.isfinite(cov).all((1,2)); ids=ids[finite]; pp=pp[finite]; cov=cov[finite]
        if not len(ids): continue
        e,v=np.linalg.eigh(cov); basis=v*np.sqrt(np.maximum(e,0))[:,None,:]
        uv=pp[:,:2]/pp[:,2,None]@k[:2,:2].T+k[:2,2]
        extent=radius*np.sqrt(np.maximum(e[:,1],0)); rings=np.ceil(np.clip(extent/3,1,max_rings)).astype(int)
        for n in np.unique(rings):
            sel=np.flatnonzero(rings==n); idx=start+ids[sel]
            # Refuse to certify footprints beyond the sampling budget.
            status[idx]='unsupported'
            sel=sel[extent[sel]<=3*max_rings]; idx=start+ids[sel]
            if not len(sel): continue
            unit=np.array([[0.,0.]]+[[radius*r/n*np.cos(a),radius*r/n*np.sin(a)] for r in range(1,n+1) for a in np.arange(8*r)*2*np.pi/(8*r)])
            samples=uv[sel,None,:]+np.einsum('nij,sj->nsi',basis[sel],unit)
            coords=[samples[:,:,1],samples[:,:,0]]
            support=map_coordinates(mask,coords,order=1,mode='constant',cval=0)
            zinv=map_coordinates(inv,coords,order=1,mode='constant',cval=0)
            good=(support>.999).all(1)&np.isfinite(zinv).all(1)&(zinv>0).all(1)
            if not good.any(): continue
            # A perspective plane has affine inverse axial depth in pixel coordinates.
            A=np.column_stack((np.ones(len(unit)),unit)); y=zinv[good]; y=y/y[:,0,None]
            pred=(y@np.linalg.pinv(A).T)@A.T
            err=np.max(np.abs(pred-y)/y,axis=1); ii=idx[good]
            residual[ii]=err; status[ii]=np.where(err<=tolerance,'continuous','discontinuity')
    return status,residual

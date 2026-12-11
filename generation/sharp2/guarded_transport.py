"""Differential of the actual guarded ray field; CPU reference, WXYZ adapter."""
import numpy as np
from scipy.spatial.transform import Rotation
from guarded_ray import GuardedRay


def transport(warp, xyz, scales, quaternions, strength=.5, chunk=16384, max_condition=3.):
    p,s,q=map(lambda a:np.asarray(a,dtype=np.float64),(xyz,scales,quaternions))
    if p.ndim!=2 or p.shape[1]!=3 or s.shape!=p.shape or q.shape!=(len(p),4): raise ValueError('invalid Gaussian shapes')
    if not isinstance(chunk,int) or chunk<1 or not np.isfinite(max_condition) or max_condition<1 or not 0<=strength<=1: raise ValueError('invalid settings')
    out=p.copy(); sizes=s.copy(); rotations=q.copy(); changed=fallback=invalid=0
    for start in range(0,len(p),chunk):
        sl=slice(start,start+chunk); x=p[sl]; a=s[sl]; b=q[sl]
        ok=np.isfinite(x).all(1)&(x[:,2]>0)&np.isfinite(a).all(1)&(a>0).all(1)&np.isfinite(b).all(1)&(np.linalg.norm(b,axis=1)>1e-12)
        invalid+=int((~ok).sum()); ids=np.flatnonzero(ok); x=x[ids]; a=a[ids]; b=b[ids]
        if not len(ids): continue
        f,grad,smooth=warp.differential(x,strength); active=(f!=1)|np.any(grad!=0,axis=1)
        ids=ids[active]; x=x[active]; a=a[active]; b=b[active]; f=f[active]; grad=grad[active]; smooth=smooth[active]
        if not len(ids): continue
        j=f[:,None,None]*(np.eye(3)+x[:,:,None]*grad[:,None,:])
        sv=np.linalg.svd(j,compute_uv=False); good=(np.linalg.det(j)>0)&(sv[:,0]<=max_condition*f)&(sv[:,-1]>=f/max_condition)&smooth
        idx=start+ids; out[idx]=x*f[:,None]; sizes[idx]=a*f[:,None]; changed+=len(ids); fallback+=int((~good).sum())
        if good.any():
            # SVD of transformed covariance square root avoids squaring its condition number.
            r=Rotation.from_quat(b[good][:,[1,2,3,0]]).as_matrix(); u,v,_=np.linalg.svd(j[good]@(r*a[good,None,:]))
            u[:,:,2]*=np.where(np.linalg.det(u)<0,-1.,1.)[:,None]
            qq=Rotation.from_matrix(u).as_quat()[:,[3,0,1,2]]
            sizes[idx[good]]=v; rotations[idx[good]]=qq
    return out,sizes,rotations,dict(method='guarded_field_analytic_jacobian',count=len(p),changed=changed,similarity_fallback=fallback,invalid_unchanged=invalid,axial_log_derivative_bounds=warp.axial_bounds(strength))


def apply(g, reference,target,focal,strength=.5):
    import torch
    from dataclasses import replace
    names=('mean_vectors','singular_values','quaternions')
    arrays=[getattr(g,n) for n in names]
    if any(a.ndim!=3 or a.shape[0]!=1 for a in arrays): raise ValueError('single Gaussian batch required')
    result=transport(GuardedRay(reference,target,focal),*[a[0].detach().float().cpu().numpy() for a in arrays],strength=strength)
    fields={n:torch.as_tensor(v,device=a.device,dtype=a.dtype)[None] for n,a,v in zip(names,arrays,result[:3])}
    return (g._replace(**fields) if hasattr(g,'_replace') else replace(g,**fields)),result[3]

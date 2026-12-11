"""Local differential of the existing bounded camera-ray warp.
Camera +Z, centered pinhole matching human_refinement.ray_factors.
Covariances are linear, not log scales. No layer ordering assumed.
"""
import numpy as np
from human_refinement import ray_factors
from camera_contract import intrinsics


def transport(xyz, covariance, reference, target, focal, strength=.5, max_condition=3., chunk=65536):
    """Finite-difference Jacobian with conservative similarity fallback.

    Returns centers, covariances, diagnostics. Differentiates the actual
    guarded warp, including its depth-dependent taper. Rejects discontinuous
    or ill-conditioned local maps. Does not change opacity or color.
    """
    p=np.asarray(xyz,dtype=np.float64); c=np.asarray(covariance,dtype=np.float64)
    if p.ndim!=2 or p.shape[1]!=3 or c.shape!=(len(p),3,3) or not np.isfinite(p).all() or not np.isfinite(c).all() or np.any(p[:,2]<=0):
        raise ValueError('invalid Gaussian arrays')
    if not np.allclose(c,c.transpose(0,2,1),rtol=1e-6,atol=1e-12) or np.any(np.linalg.eigvalsh(c)<=0):
        raise ValueError('covariance must be symmetric positive definite')
    if not np.isfinite(max_condition) or max_condition<1 or chunk<1: raise ValueError('invalid guard')
    k=intrinsics(focal,np.shape(reference))
    out=np.empty_like(p); cov=np.empty_like(c); fallback=0
    for start in range(0,len(p),chunk):
        sl=slice(start,start+chunk); x=p[sl]; z=x[:,2]; f=ray_factors(x,reference,target,focal,strength).astype(float)
        out[sl]=x*f[:,None]
        # Step corresponds to roughly 0.1 pixel transversely; relative axial step.
        h=z[:,None]*np.array([.1/k[0,0],.1/k[1,1],1e-3])
        h=np.maximum(h,1e-9); h[:,2]=np.minimum(h[:,2],z*.25)
        grad=np.empty_like(x); asym=np.zeros(len(x))
        for axis in range(3):
            d=np.zeros_like(x); d[:,axis]=h[:,axis]
            plus=ray_factors(x+d,reference,target,focal,strength).astype(float)
            minus=ray_factors(x-d,reference,target,focal,strength).astype(float)
            grad[:,axis]=(plus-minus)/(2*h[:,axis])
            asym=np.maximum(asym,np.abs(plus+minus-2*f))
        j=f[:,None,None]*np.eye(3)+x[:,:,None]*grad[:,None,:]
        sv=np.linalg.svd(j,compute_uv=False)
        good=(np.linalg.det(j)>0)&(sv[:,0]<=max_condition*f)&(sv[:,-1]>=f/max_condition)&(asym<.002)
        fallback+=int((~good).sum()); j[~good]=f[~good,None,None]*np.eye(3)
        v=j@c[sl]@j.transpose(0,2,1); cov[sl]=(v+v.transpose(0,2,1))*.5
    return out,cov,{'count':len(p),'similarity_fallback':fallback,'method':'guarded_numeric_jacobian'}

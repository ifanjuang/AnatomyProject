"""Conservative 3D moment transport for the existing GuardedRay field.

CPU reference implementation. The caller must enforce full finite-support
admission on the reference AND target raster. Positive cubature weights,
independent axis/corner consistency check; neither is a certified error bound.
Reject rather than flatten a primitive when the approximation is unreliable.
"""
import itertools
import numpy as np
from scipy.spatial.transform import Rotation

STATUS = {0:'unchanged',1:'jacobian',2:'sigma',3:'rejected',4:'invalid'}


def _whiten(root, x):
    return np.linalg.solve(root, x)


def transport(warp, xyz, scales, quaternions, *, strength=.5, chunk=4096,
              max_condition=3., affine_tol=.035, nonlinear_tol=.25, moment_tol=.10):
    p,s,q=map(lambda a:np.asarray(a,dtype=np.float64),(xyz,scales,quaternions))
    if p.ndim!=2 or p.shape[1]!=3 or s.shape!=p.shape or q.shape!=(len(p),4):
        raise ValueError('invalid Gaussian shapes')
    if (type(chunk) is not int or chunk<1 or not np.isfinite([strength,max_condition,affine_tol,nonlinear_tol,moment_tol]).all()
        or not 0<=strength<=1 or max_condition<1 or not 0<affine_tol<nonlinear_tol or moment_tol<=0):
        raise ValueError('invalid transport settings')
    out=p.copy(); sizes=s.copy(); rotations=q.copy(); status=np.zeros(len(p),np.uint8)
    nonlinearity=np.full(len(p),np.nan); discrepancy=nonlinearity.copy()
    axis=np.concatenate((np.eye(3),-np.eye(3)),axis=0)*np.sqrt(3.)
    corner=np.array(list(itertools.product((-1.,1.),repeat=3)))
    nodes=np.concatenate((axis,corner))  # every node is inside 2-sigma ellipsoid
    eye=np.eye(3)
    for start in range(0,len(p),chunk):
        stop=min(start+chunk,len(p)); x,a,b=p[start:stop],s[start:stop],q[start:stop]
        ok=np.isfinite(x).all(1)&(x[:,2]>0)&np.isfinite(a).all(1)&(a>0).all(1)&np.isfinite(b).all(1)&(np.abs(np.linalg.norm(b,axis=1)-1)<=1e-4)
        status[start:stop][~ok]=4
        ids=np.flatnonzero(ok)+start
        if not len(ids):continue
        x,a,b=p[ids],s[ids],q[ids]
        root=Rotation.from_quat(b[:,[1,2,3,0]]).as_matrix()*a[:,None,:]
        offsets=np.einsum('nij,kj->nki',root,nodes)
        samples=x[:,None,:]+offsets
        f,grad,smooth=warp.differential(x,strength)
        j=f[:,None,None]*(eye+x[:,:,None]*grad[:,None,:])
        sv=np.linalg.svd(j,compute_uv=False)
        good=(np.linalg.det(j)>0)&(sv[:,0]<=max_condition*f)&(sv[:,-1]>=f/max_condition)&(samples[...,2]>0).all(1)
        status[ids]=3
        if not good.any():continue
        ids,x,a,b,root,samples,offsets,f,j,smooth=[v[good] for v in (ids,x,a,b,root,samples,offsets,f,j,smooth)]
        sf=warp.differential(samples.reshape(-1,3),strength)[0].reshape(len(ids),len(nodes))
        # Evaluate displacement rather than subtracting large absolute centers.
        displacement=samples*(sf-1)[...,None]
        center_displacement=x*(f-1)[:,None]
        linear_root=j@root
        residual=displacement-center_displacement[:,None,:]-np.einsum('nij,nkj->nki',j-eye,offsets)
        whitened=_whiten(linear_root,residual.transpose(0,2,1)).transpose(0,2,1)
        error=np.linalg.norm(whitened,axis=2).max(1)
        nonlinearity[ids]=error
        # Identity must remain bit-exact, including quaternion and axis order.
        identity=(f==1)&(sf==1).all(1)&(j==eye).all((1,2))
        status[ids[identity]]=0
        affine=(error<=affine_tol)&smooth&~identity
        # For non-affine cases, compare two positive-weight moment rules.
        # Work relative to the transformed center to reduce cancellation.
        mapped=offsets+displacement-center_displacement[:,None,:]
        ax=mapped[:,:6]; co=mapped[:,6:]
        ma=ax.mean(1); mc=co.mean(1)
        ar=(ax-ma[:,None,:]).transpose(0,2,1)/np.sqrt(6.)
        cr=(co-mc[:,None,:]).transpose(0,2,1)/np.sqrt(8.)
        aw=_whiten(linear_root,ar); cw=_whiten(linear_root,cr)
        dc=aw@aw.transpose(0,2,1)-cw@cw.transpose(0,2,1)
        dm=_whiten(linear_root,(ma-mc)[...,None])[...,0]
        agreement=np.maximum(np.linalg.norm(dm,axis=1),np.linalg.norm(dc,axis=(1,2))/np.sqrt(3.))
        discrepancy[ids]=agreement
        sigma=~affine&~identity&(error<=nonlinear_tol)&(agreement<=moment_tol)
        # Reject near singular cubature covariance relative to the affine result.
        ss=np.linalg.svd(aw,compute_uv=False)
        sigma &= (ss[:,-1]>=1/max_condition)&(ss[:,0]<=max_condition)
        for mask,roots,centers,code in ((affine,linear_root,x*f[:,None],1),(sigma,ar,x*f[:,None]+ma,2)):
            if not mask.any():continue
            u,v,_=np.linalg.svd(roots[mask],full_matrices=False)
            valid=np.isfinite(v).all(1)&(v>0).all(1)&np.isfinite(centers[mask]).all(1)&(centers[mask,2]>0)
            dest=ids[mask][valid]; u=u[valid]; v=v[valid]
            if not len(dest):continue
            u[:,:,2]*=np.where(np.linalg.det(u)<0,-1.,1.)[:,None]
            quat=Rotation.from_matrix(u).as_quat()[:,[3,0,1,2]]
            # Keep quaternion sign consistent with the input where possible.
            quat*=np.where((quat*q[dest]).sum(1)<0,-1.,1.)[:,None]
            out[dest]=centers[mask][valid];sizes[dest]=v;rotations[dest]=quat;status[dest]=code
    return out,sizes,rotations,dict(status=status,nonlinearity=nonlinearity,moment_disagreement=discrepancy)

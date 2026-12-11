"""Bounded curvature-guided split placement, CPU proposal math / native GPU sampling.

The observed turning angle is evidence, not ground-truth curvature. No point
is snapped onto the depth prior. Independent footprint and renderer checks
remain mandatory. Four tangent directions, three separations, bounded batches.
"""
import numpy as np
import torch
from topology_moments import covariances


def plan(state, indices, normals, sampler, K, *, fraction=.5, batch=128):
    """Return optional (unit tangent direction, fraction) for each row.

    Compare turning per covariance-normalized displacement. A flat or
    unresolved surface has no directional evidence: retain the fixed split.
    Favor a turning angle of ~8 degrees, never exceed 16 degrees. Thresholds
    are conservative experimental policy, not calibrated curvature estimates.
    """
    ids=np.asarray(indices,dtype=np.intp);n=np.asarray(normals,dtype=np.float64)
    if ids.ndim!=1 or n.shape!=(len(ids),3) or not np.isfinite(n).all() or not np.allclose(np.linalg.norm(n,axis=1),1.,atol=1e-4) or np.any(ids<0) or np.any(ids>=len(state['ids'])) or not 0<fraction<=.8 or type(batch) is not int or not 1<=batch<=4096:raise ValueError('invalid placement inputs')
    result=[]
    # Stable candidate order: original direction, other tangent, diagonals.
    fractions=np.array([fraction,min(.8,1.25*fraction),.5*fraction])
    for start in range(0,len(ids),batch):
        ii=ids[start:start+batch];nn=n[start:start+batch];p=state['means'][ii].astype(np.float64)
        C=covariances(state['scales'][ii],state['quats'][ii]);P=np.eye(3)-nn[:,:,None]*nn[:,None,:]
        _,U=np.linalg.eigh(P@C@P);a=U[:,:,-1];b=np.cross(nn,a);b/=np.linalg.norm(b,axis=1)[:,None]
        directions=np.stack((a,b,(a+b)/np.sqrt(2),(a-b)/np.sqrt(2)),axis=1)
        solved=np.linalg.solve(C,directions.transpose(0,2,1)).transpose(0,2,1)
        sigma=1/np.sqrt(np.sum(directions*solved,axis=-1))
        d=directions[:,:,None,:]*sigma[:,:,None,None]*fractions[None,None,:,None]
        xyz=p[:,None,None,None,:]+d[:,:,:,None,:]*np.array([-1.,1.])[None,None,None,:,None]
        t=torch.as_tensor(xyz.reshape(-1,3),device=sampler.depth.device,dtype=sampler.depth.dtype)
        obs=sampler.sample_xyz(t,K)
        # Sampled normals must have native support and remain near the actual
        # 3D center. A large angle or an unsupported sample is not a split signal.
        valid=obs['valid']&obs['normal_valid']&((obs['depth'].log()-t[:,2].log()).abs()<=.03)
        normals_t=obs['normals'].reshape(-1,4,3,2,3)
        good=valid.reshape(-1,4,3,2).all(-1)
        center=torch.as_tensor(nn,device=t.device,dtype=t.dtype)
        facing=(normals_t*center[:,None,None,None,:]).sum(-1).abs()
        good &= (facing>=np.cos(np.deg2rad(25))).all(-1)
        turn=torch.rad2deg(torch.acos((normals_t[...,0,:]*normals_t[...,1,:]).sum(-1).clamp(-1,1)))
        # Native projected distance: reject subpixel directional evidence.
        camera=torch.as_tensor(K,device=t.device,dtype=t.dtype)
        uv=t[:,:2]@camera[:2,:2].T/t[:,2,None]+camera[:2,2]
        uv=uv.reshape(-1,4,3,2,2);span=(uv[...,0,:]-uv[...,1,:]).norm(dim=-1)
        good &= (span>=2.)&torch.isfinite(turn)&(turn<=16.)
        angles=turn.cpu().numpy();ok=good.cpu().numpy()
        for j in range(len(ii)):
            # Estimate direction from the largest admissible resolved probe,
            # not from a tiny separation dominated by quantization noise.
            demand=np.full(4,-np.inf)
            for k in range(4):
                available=np.flatnonzero(ok[j,k])
                if available.size:
                    r=available[np.argmax(fractions[available])]
                    if angles[j,k,r]>=1.:demand[k]=angles[j,k,r]/fractions[r]
            axis=int(np.argmax(demand))
            if not np.isfinite(demand[axis]):result.append(None);continue
            choices=np.flatnonzero(ok[j,axis]);r=min(choices,key=lambda q:(abs(float(angles[j,axis,q])-8.),abs(float(fractions[q])-fraction),int(q)))
            result.append((directions[j,axis].copy(),float(fractions[r])))
    return result

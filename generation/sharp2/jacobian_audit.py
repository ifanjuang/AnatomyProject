"""7E: distinguish the ideal field differential from actual Gaussian moments.

All metrics are relative to the similarity baseline. A covariance cannot
identify a unique deformation gradient. Normal-direction thickness is a
proxy from the native ellipsoid's short axis, not an observed surface normal.
Rows not changed by the transaction have NaN metrics and an explicit mask.
"""
import numpy as np
import torch
from adaptive_confidence import _rotation
from guarded_ray import GuardedRay
from hybrid_transport_torch import TorchGuardedRay

METRICS=('stretch_min','stretch_mid','stretch_max','determinant','condition',
         'deviatoric_log_strain','camera_axis_shear','actual_volume_ratio',
         'covariance_vs_jacobian_min','covariance_vs_jacobian_max',
         'center_residual_relative','normal_thickness_ratio')


def _summary(x):
    x=x[np.isfinite(x)].astype(np.float64,copy=False)
    if not len(x):return dict(count=0)
    q=np.quantile(x,[0,.05,.5,.95,.99,1])
    return dict(count=len(x),**dict(zip(('min','p05','median','p95','p99','max'),map(float,q))))


@torch.no_grad()
def audit(before,after,reference,target,admission,focal,strength,*,chunk=4096):
    if type(chunk) is not int or chunk<1 or not 0<strength<=1:raise ValueError('invalid differential audit settings')
    p,s,q=(getattr(before,k)[0] for k in ('mean_vectors','singular_values','quaternions'))
    pp,ss,qq=(getattr(after,k)[0] for k in ('mean_vectors','singular_values','quaternions'))
    if p.shape!=pp.shape or s.shape!=ss.shape or q.shape!=qq.shape or p.shape!=s.shape or q.shape!=(len(p),4):raise ValueError('invalid audit row contract')
    if not all(bool(torch.isfinite(x).all()) for x in (p,s,q,pp,ss,qq)) or not bool((s>0).all()&(ss>0).all()&(p[:,2]>0).all()&(pp[:,2]>0).all()):raise ValueError('invalid audit geometry')
    if not bool(((q.norm(dim=1)-1).abs()<1e-4).all()&((qq.norm(dim=1)-1).abs()<1e-4).all()):raise ValueError('invalid audit rotations')
    r,t,a=(np.asarray(x,dtype=np.float32) for x in (reference,target,admission))
    if r.shape!=t.shape or r.shape!=a.shape or r.ndim!=2 or not np.isfinite(a).all() or np.any((a<0)|(a>1)):raise ValueError('invalid audit field')
    active=np.isfinite(r)&(r>0)&np.isfinite(t)&(t>0)&(a>=.999)
    warp=TorchGuardedRay(GuardedRay(np.where(active,r,np.nan),np.where(active,t,np.nan),focal),p.device)
    changed=((p!=pp)|(s!=ss)).any(1)|(q!=qq).any(1)
    ids=torch.where(changed)[0]; n=len(p)
    out={k:np.full(n,np.nan,np.float32) for k in METRICS}
    out['changed']=changed.cpu().numpy();out['smooth']=np.zeros(n,bool)
    out['normal_proxy_valid']=np.zeros(n,bool)
    eye=torch.eye(3,dtype=torch.float64,device=p.device)
    nonsmooth=0
    for dest in ids.split(chunk):
        if not len(dest):continue
        x,a0,q0,y,a1,q1=(z[dest].double() for z in (p,s,q,pp,ss,qq))
        f,grad,smooth=warp.differential(x,strength)
        J=f[:,None,None]*(eye+x[:,:,None]*grad[:,None,:])
        sv=torch.linalg.svdvals(J);det=torch.linalg.det(J)
        if not bool(torch.isfinite(sv).all()&(det>0).all()&(sv[:,-1]>0).all()):raise ValueError('invalid accepted local differential')
        R=_rotation(q0/q0.norm(dim=1,keepdim=True)); R1=_rotation(q1/q1.norm(dim=1,keepdim=True))
        L=R*a0[:,None,:]; L1=R1*a1[:,None,:]; ideal=J@L
        # Generalised relative covariance stretch: singular values of ideal^-1 L1.
        # Invariant to eigenvector order/sign of either Gaussian.
        rel=torch.linalg.svdvals(torch.linalg.solve(ideal,L1))
        logs=sv.log(); dev=(logs-logs.mean(1,keepdim=True)).norm(dim=1)
        # Off-diagonal entries of the right stretch metric, camera axes fixed.
        C=J.transpose(1,2)@J; diag=C.diagonal(dim1=1,dim2=2).sqrt()
        corr=C/(diag[:,:,None]*diag[:,None,:]); shear=(corr-eye).norm(dim=(1,2))/2**.5
        order=a0.argsort(dim=1); short=order[:,0]; mid=order[:,1]
        idx=torch.arange(len(dest),device=p.device); normal=R[idx,:,short]
        normal_ok=a0[idx,short]<=.5*a0[idx,mid]
        # Compare actual and original thickness along the transported proxy normal.
        normal1=torch.linalg.solve(J.transpose(1,2),normal[...,None]).squeeze(-1)
        normal1=normal1/normal1.norm(dim=1,keepdim=True)
        thick=(L1.transpose(1,2)@normal1[...,None]).squeeze(-1).norm(dim=1)/a0[idx,short]
        thick=torch.where(normal_ok,thick,torch.nan)
        center=(y-x*f[:,None]).norm(dim=1)/x[:,2]
        vals=(sv[:,2],sv[:,1],sv[:,0],det,sv[:,0]/sv[:,2],dev,shear,
              (a1.log()-a0.log()).sum(1).exp(),rel[:,2],rel[:,0],center,thick)
        di=dest.cpu().numpy()
        for k,v in zip(METRICS,vals):
            if k!='normal_thickness_ratio' and not bool(torch.isfinite(v).all()):raise ValueError('invalid audit metric')
            out[k][di]=v.float().cpu().numpy()
        out['smooth'][di]=smooth.cpu().numpy();out['normal_proxy_valid'][di]=normal_ok.cpu().numpy()
        nonsmooth+=int((~smooth).sum())
    report=dict(status='diagnostic_only',changed_rows=len(ids),nonsmooth_rows=nonsmooth,
        normal_proxy_rows=int(out['normal_proxy_valid'].sum()),metrics={k:_summary(out[k]) for k in METRICS},
        baseline='uniform_similarity',independent_view_validated=False,
        notes=['Jacobian describes the continuous proposed field, not the discontinuous final row selection.',
               'Actual volume is ellipsoid volume ratio, not physical surface volume.',
               'Covariance relative singular values describe moment disagreement, not uniquely determined material strain.',
               'Thickness normal is an anisotropic Gaussian short-axis proxy; no external normal evidence.'])
    return report,out

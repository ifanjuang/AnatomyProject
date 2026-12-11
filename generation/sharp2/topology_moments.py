"""Conservative deterministic Gaussian mixture proposals (CPU reference).
Optical-thickness volume mass is a surrogate, NOT 3DGS alpha compositing.
All proposals must pass a paired renderer gate. WXYZ, metres, linear opacity.
"""
import numpy as np
from scipy.spatial.transform import Rotation

FIELDS={'ids','means','scales','quats','opacities','colors'}

def covariances(s,q):
    R=Rotation.from_quat(np.asarray(q)[:,[1,2,3,0]]).as_matrix()
    return (R*np.asarray(s,dtype=np.float64)[:,None,:]**2)@R.transpose(0,2,1)

def encode(C):
    v,R=np.linalg.eigh(C)
    if np.any(v<=0) or not np.isfinite(v).all() or np.any(v[:,-1]/v[:,0]>1e10):raise ValueError('unstable covariance')
    R[:,:,0]*=np.linalg.det(R)[:,None]
    return np.sqrt(v),Rotation.from_matrix(R).as_quat()[:,[3,0,1,2]]

def mass(s,o):
    return -np.log1p(-np.asarray(o,dtype=np.float64))*np.prod(s.astype(np.float64),axis=1)

def opacity(m,s):
    o=-np.expm1(-m/np.prod(s,axis=1))
    if not np.isfinite(o).all() or np.any((o<.0001)|(o>.9999)):raise ValueError('opacity outside safe range')
    return o

def _rows(state,idx):
    if set(state)!=FIELDS:raise ValueError('only degree-zero canonical state supported')
    return {k:v[idx].copy() for k,v in state.items()}

def _ids(state,start,n):
    if start<=int(state['ids'].max()) or start+n-1>np.iinfo(state['ids'].dtype).max:raise ValueError('invalid fresh IDs')
    return np.arange(start,start+n,dtype=state['ids'].dtype)

def split(state,idx,normals,*,fraction=.5,start_id,directions=None):
    """Two equal-weight children. Tangential displacement bounded in the inverse covariance metric.
    Using a rank-one covariance downdate ensures SPD and exact first two moments.
    """
    idx=np.asarray(idx,dtype=np.intp); n=np.asarray(normals,dtype=np.float64)
    if idx.ndim!=1 or not len(idx) or len(np.unique(idx))!=len(idx) or np.any(idx<0) or np.any(idx>=len(state['ids'])) or n.shape!=(len(idx),3) or not np.isfinite(n).all() or not np.allclose(np.linalg.norm(n,axis=1),1,atol=1e-4) or not 0<fraction<=.8:raise ValueError('invalid split inputs')
    x=_rows(state,idx)
    C=covariances(x['scales'],x['quats']); P=np.eye(3)-n[:,:,None]*n[:,None,:]
    # Choose displacement in tangent plane directly, with inverse covariance
    # metric limiting the downdate even when the tangent plane is misaligned.
    _,axes=np.linalg.eigh(P@C@P); v=axes[:,:,-1]
    if directions is not None:
        v=np.asarray(directions,dtype=np.float64)
        if v.shape!=n.shape or not np.isfinite(v).all() or not np.allclose(np.linalg.norm(v,axis=1),1.,atol=1e-5) or np.any(np.abs(np.sum(v*n,axis=1))>1e-5):raise ValueError('invalid tangent split direction')
    d=fraction*v/np.sqrt(np.einsum('ni,ni->n',v,np.linalg.solve(C,v[...,None])[...,0]))[:,None]
    S,Q=encode(C-d[:,:,None]*d[:,None,:]); o=opacity(mass(x['scales'],x['opacities'])/2,S)
    add={k:np.repeat(v,2,axis=0) for k,v in x.items()}; add['ids']=_ids(state,start_id,2*len(idx))
    add['means']=(x['means'][:,None,:]+d[:,None,:]*np.array([-1,1])[None,:,None]).reshape(-1,3)
    add['scales']=np.repeat(S,2,axis=0);add['quats']=np.repeat(Q,2,axis=0);add['opacities']=np.repeat(o,2)
    add={k:v.astype(state[k].dtype) for k,v in add.items()}
    return dict(remove=x['ids'],add=add,parents={int(k):[int(p)] for k,p in zip(add['ids'],np.repeat(x['ids'],2))})

def merge(state,pairs,*,start_id):
    pairs=np.asarray(pairs,dtype=np.intp)
    if pairs.ndim!=2 or pairs.shape[1]!=2 or not len(pairs) or np.unique(pairs).size!=pairs.size or np.any(pairs<0) or np.any(pairs>=len(state['ids'])):raise ValueError('invalid disjoint merge pairs')
    x=_rows(state,pairs.ravel()); C=covariances(x['scales'],x['quats']).reshape(-1,2,3,3)
    m=mass(x['scales'],x['opacities']).reshape(-1,2); total=m.sum(1); w=m/total[:,None]
    p=x['means'].astype(np.float64).reshape(-1,2,3); mean=(p*w[...,None]).sum(1); d=p-mean[:,None]
    S,Q=encode(((C+d[:,:,:,None]*d[:,:,None,:])*w[...,None,None]).sum(1)); o=opacity(total,S)
    add=dict(ids=_ids(state,start_id,len(pairs)),means=mean,scales=S,quats=Q,opacities=o,colors=(x['colors'].reshape(-1,2,3)*w[...,None]).sum(1))
    add={k:v.astype(state[k].dtype) for k,v in add.items()}
    return dict(remove=x['ids'],add=add,parents={int(k):[int(i) for i in p] for k,p in zip(add['ids'],x['ids'].reshape(-1,2))})

def compatible_pairs(state,eligible,normals,*,limit=128):
    """Bounded nearest-neighbour proposals, not a complete overlap graph.
    Both endpoints must be visible and surface-admitted. Protect parallel layers.
    """
    from scipy.spatial import cKDTree
    ids=np.flatnonzero(eligible); n=np.asarray(normals)
    if len(ids)<2:return np.empty((0,2),np.intp)
    p=state['means'][ids]; s=state['scales'][ids]; C=covariances(s,state['quats'][ids]); c=state['colors'][ids]
    # Limit queried candidates, while the search tree includes all admitted GS.
    query=np.argsort(s.max(1),kind='stable')[:min(len(ids),limit*16)]
    _,near=cKDTree(p).query(p[query],k=min(len(ids),8)); candidates=[]
    for i,ns in zip(query,near):
        for j in ns:
            if i==j:continue
            d=p[j].astype(float)-p[i]; A=C[i]; B=C[j]
            if abs(n[ids[i]]@n[ids[j]])<.98 or np.max(abs(c[i]-c[j]))>.025:continue
            if max(abs(d@n[ids[i]]),abs(d@n[ids[j]]))>.25*min(s[i].min(),s[j].min()):continue
            if np.linalg.norm(A-B)>.15*np.linalg.norm(A+B):continue
            dist=float(d@np.linalg.solve(A+B,d))
            if dist<=.15:candidates.append((dist,min(i,j),max(i,j)))
    used=set(); pairs=[]
    for _,i,j in sorted(set(candidates)):
        if i in used or j in used:continue
        pairs.append((ids[i],ids[j]));used.update((i,j))
        if len(pairs)>=limit:break
    return np.asarray(pairs,dtype=np.intp).reshape(-1,2)


def orient_split_children(add, normals, *, max_whitened_change=.65, max_normal_angle=25.):
    """Adapt each equal-mass sibling covariance to its own observed normal.

    This is a conservative differential correction, not an unconstrained
    normal fit. C_minus=B+D, C_plus=B-D; offsets and mass stay fixed.
    ||B^-1/2 D B^-1/2||_2 <= cap < 1 ensures positive definiteness.
    The common covariance cannot rotate freely while preserving moments.
    Invalid, ambiguous or non-improving normal observations keep the input.
    """
    n=np.asarray(normals,dtype=np.float64)
    count=len(add['ids'])
    if count%2 or n.shape!=(count,3) or not 0<max_whitened_change<1 or not 0<max_normal_angle<90:
        raise ValueError('invalid sibling orientation inputs')
    result={k:v.copy() for k,v in add.items()}
    changed=np.zeros(count//2,dtype=bool)
    cov=covariances(add['scales'],add['quats']).reshape(-1,2,3,3)
    masses=mass(add['scales'],add['opacities']).reshape(-1,2)
    for i,(pair,ns,m) in enumerate(zip(cov,n.reshape(-1,2,3),masses)):
        if not np.isfinite(ns).all() or not np.allclose(np.linalg.norm(ns,axis=1),1.,atol=1e-4):continue
        # Only the equal-mass, equal-covariance proposals of split() qualify.
        if not np.allclose(pair[0],pair[1],rtol=1e-6,atol=1e-18) or not np.isclose(m[0],m[1],rtol=1e-6,atol=0):continue
        B=(pair[0]+pair[1])*.5
        vals,vec=np.linalg.eigh(B); axis=vec[:,0]
        if vals[0]<=0 or vals[0]>=.25*vals[1]:continue
        ns=ns*np.where(ns@axis<0,-1.,1.)[:,None]
        initial=np.arccos(np.clip(ns@axis,-1,1))
        if initial.max()>np.deg2rad(max_normal_angle):continue
        # Rotate the minor axis toward each observation via shortest-arc SO(3).
        targets=[]
        for normal in ns:
            v=np.cross(axis,normal); c=float(axis@normal)
            X=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]])
            R=np.eye(3)+X+X@X/(1+c)
            targets.append(R@B@R.T)
        D=(targets[0]-targets[1])*.5;D=(D+D.T)*.5
        invroot=(vec/np.sqrt(vals))@vec.T
        rho=float(np.max(np.abs(np.linalg.eigvalsh(invroot@D@invroot))))
        if not np.isfinite(rho) or rho<=1e-10:continue
        strength=min(1.,max_whitened_change/rho)
        for factor in (1.,.5,.25,.125):
            correction=D*(strength*factor)
            C=np.stack((B+correction,B-correction))
            try:
                s,q=encode(C);o=opacity(m,s)
            except (ValueError,np.linalg.LinAlgError):continue
            # Test the actual encoded precision, not only the FP64 proposal.
            sl=slice(2*i,2*i+2);s=s.astype(add['scales'].dtype);q=q.astype(add['quats'].dtype);o=o.astype(add['opacities'].dtype)
            actual=covariances(s,q);lam,U=np.linalg.eigh(actual)
            if np.any(lam[:,0]>=.25*lam[:,1]):continue
            angles=np.arccos(np.clip(np.abs(np.einsum('ni,ni->n',U[:,:,0],ns)),0,1))
            if np.any(angles>initial+1e-6) or initial.sum()-angles.sum()<np.deg2rad(.1):continue
            actual_m=mass(s,o)
            if not np.allclose(actual_m,m,rtol=2e-6,atol=0):continue
            # Test conservation in whitened coordinates, including quantization.
            average=(actual*actual_m[:,None,None]).sum(0)/actual_m.sum()
            if np.linalg.norm(invroot@(average-B)@invroot,ord=2)>2e-5:continue
            result['scales'][sl]=s;result['quats'][sl]=q;result['opacities'][sl]=o
            changed[i]=True;break
    return result,changed


def multi_split(state,idx,normal,*,count,fraction=.5,start_id,direction=None):
    """One parent -> 3 collinear or 4 bidirectional equal-mass children.
    Displacements have zero mean; covariance downdate is their second moment.
    The tangent basis is orthogonal in the parent inverse covariance metric.
    No normal-map orientation or new depth estimate is imposed here.
    """
    if type(count) is not int or count not in (2,3,4):raise ValueError('invalid child count')
    n=np.asarray(normal,dtype=np.float64)
    if count==2:
        return split(state,[idx],n[None],fraction=fraction,start_id=start_id,directions=None if direction is None else np.asarray(direction)[None])
    if type(idx) not in (int,np.int64,np.int32) or not 0<=idx<len(state['ids']) or n.shape!=(3,) or not np.isfinite(n).all() or not np.isclose(np.linalg.norm(n),1,atol=1e-5) or not 0<fraction<=.8:raise ValueError('invalid multi split inputs')
    x=_rows(state,np.array([idx]));C=covariances(x['scales'],x['quats'])[0];P=np.eye(3)-np.outer(n,n)
    _,axes=np.linalg.eigh(P@C@P);u=axes[:,-1] if direction is None else np.asarray(direction,dtype=np.float64)
    if u.shape!=(3,) or not np.isfinite(u).all() or not np.isclose(np.linalg.norm(u),1,atol=1e-5) or abs(u@n)>1e-5:raise ValueError('invalid tangent direction')
    def inner(a,b):return float(a@np.linalg.solve(C,b))
    u=u/np.sqrt(inner(u,u));d=fraction*u
    if count==3:
        offsets=np.sqrt(1.5)*np.array([-1.,0.,1.])[:,None]*d
    else:
        v=np.cross(n,u);v=v-inner(u,v)*u;v=v/np.sqrt(inner(v,v));e=fraction*v
        offsets=np.array([-d-e,-d+e,d-e,d+e])
    S,Q=encode((C-offsets.T@offsets/count)[None]);o=opacity(mass(x['scales'],x['opacities'])/count,S)
    add={k:np.repeat(v,count,axis=0) for k,v in x.items()};add['ids']=_ids(state,start_id,count)
    add['means']=x['means']+offsets;add['scales']=np.repeat(S,count,axis=0);add['quats']=np.repeat(Q,count,axis=0);add['opacities']=np.repeat(o,count)
    add={k:v.astype(state[k].dtype) for k,v in add.items()}
    return dict(remove=x['ids'],add=add,parents={int(k):[int(x['ids'][0])] for k in add['ids']})

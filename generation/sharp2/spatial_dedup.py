"""Conservative cross-view Gaussian selection, without averaging appearance."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation


def unique_against(candidate, reference, *, max_distance=.01, mahalanobis=.25):
    """Keep distinct candidates; bounded search deliberately misses distant overlaps.

    Compare only across views. Require similar shape and DC colour when available.
    """
    def geometry(v):
        p=np.column_stack([v[k] for k in ('x','y','z')]).astype(float)
        s=np.column_stack([v[f'scale_{i}'] for i in range(3)]).astype(float)
        q=np.column_stack([v[f'rot_{i}'] for i in (1,2,3,0)])
        if not np.isfinite(s).all() or np.any(abs(s)>40):
            raise ValueError('invalid Gaussian log scales')
        return p,s,q
    p,s,q=geometry(candidate); r,t,u=geometry(reference)
    keep=np.ones(len(p),bool)
    if not len(r) or not len(p): return keep
    tree=cKDTree(r)
    names=candidate.dtype.names
    for start in range(0,len(p),4096):
        end=min(start+4096,len(p))
        # Bounded neighbour count avoids quadratic memory in dense regions.
        dist,idx=tree.query(p[start:end],k=min(8,len(r)),distance_upper_bound=max_distance)
        idx=np.asarray(idx).reshape(end-start,-1)
        for col in range(idx.shape[1]):
            a=np.flatnonzero((idx[:,col]<len(r)) & keep[start:end])+start
            if not len(a): continue
            b=idx[a-start,col]
            similar=np.max(abs(np.sort(s[a],axis=1)-np.sort(t[b],axis=1)),axis=1)<.35
            if all(f'f_dc_{i}' in names for i in range(3)):
                similar &= np.max(abs(np.column_stack([candidate[f'f_dc_{i}'][a]-reference[f'f_dc_{i}'][b] for i in range(3)])),axis=1)<.12
            # Directional appearance is not interchangeable merely because DC matches.
            for k in names:
                if k.startswith('f_rest_') or k=='opacity':
                    similar &= abs(candidate[k][a]-reference[k][b])<.12
            a,b=a[similar],b[similar]
            if not len(a): continue
            A=Rotation.from_quat(q[a]).as_matrix(); B=Rotation.from_quat(u[b]).as_matrix()
            C=(A*np.exp(2*s[a])[:,None,:])@A.transpose(0,2,1)
            D=(B*np.exp(2*t[b])[:,None,:])@B.transpose(0,2,1)
            # Shape agreement in world axes protects crossing thin surfaces.
            shape=np.linalg.norm(C-D,axis=(1,2))/np.maximum(np.linalg.norm(C+D,axis=(1,2)),1e-30)
            delta=p[a]-r[b]
            m=np.einsum('ni,ni->n',delta,np.linalg.solve(C+D+np.eye(3)*1e-16,delta[...,None])[...,0])
            keep[a[(shape<.2)&(m<mahalanobis)]]=False
    return keep

"""Bounded CPU candidate graph; geometric affinity is not surface connectivity."""
import numpy as np
from scipy.spatial import cKDTree


def neighborhood(xyz, covariance, *, layers=None, k=32, radius=3., batch=4096):
    p=np.asarray(xyz,dtype=float); c=np.asarray(covariance,dtype=float)
    n=len(p)
    if p.shape!=(n,3) or c.shape!=(n,3,3) or not np.isfinite(p).all() or not np.isfinite(c).all():
        raise ValueError('invalid geometry')
    if not isinstance(k,int) or k<1 or not isinstance(batch,int) or batch<1 or not np.isfinite(radius) or radius<=0:
        raise ValueError('invalid settings')
    if not np.allclose(c,c.transpose(0,2,1),rtol=1e-7,atol=1e-14) or np.any(np.linalg.eigvalsh(c)<=0):
        raise ValueError('covariance must be SPD')
    l=None if layers is None else np.asarray(layers)
    if l is not None and (l.shape!=(n,) or l.dtype.kind not in 'iu' or np.any(l<0)):
        raise ValueError('invalid layer provenance')
    # Separate searches avoid crowding out the other layer in dense regions.
    groups=[np.arange(n)] if l is None else [np.flatnonzero(l==v) for v in np.unique(l)]
    trees=[cKDTree(p[g]) for g in groups]
    for start in range(0,n,batch):
        src=np.arange(start,min(start+batch,n)); rows=[]
        for g,tree in zip(groups,trees):
            if not len(g): continue
            _,idx=tree.query(p[src],k=min(k+1,len(g)))
            idx=np.asarray(idx).reshape(len(src),-1)
            a=np.repeat(src,idx.shape[1]); b=g[idx.ravel()]; keep=a!=b
            a,b=a[keep],b[keep]; delta=p[b]-p[a]
            # Symmetric pooled covariance, not a physical connection.
            q=np.einsum('ni,ni->n',delta,np.linalg.solve(c[a]+c[b],delta[...,None])[...,0])
            keep=q<=radius**2; a,b,q=a[keep],b[keep],q[keep]
            relation=np.full(len(a),-1,dtype=np.int8) if l is None else (l[a]!=l[b]).astype(np.int8)
            rows.append((a,b,q,relation))
        if rows:
            yield tuple(np.concatenate(v) for v in zip(*rows))


def root_ids(count):
    """Asset-local IDs, stable only if persisted with the original ordering."""
    if not isinstance(count,(int,np.integer)) or count<0: raise ValueError('invalid count')
    return np.arange(count,dtype=np.uint64)


def child_ids(next_id, parents, counts):
    p=np.asarray(parents); c=np.asarray(counts)
    if p.ndim!=1 or c.shape!=p.shape or p.dtype.kind not in 'iu' or c.dtype.kind not in 'iu' or np.any(p<0) or np.any(c<0): raise ValueError('invalid lineage')
    total=sum(map(int,c)); limit=2**64
    if not isinstance(next_id,(int,np.integer)) or not 0<=int(next_id)<=limit or (len(p) and int(p.max())>=int(next_id)) or int(next_id)+total>limit: raise ValueError('invalid ID allocation')
    return np.arange(total,dtype=np.uint64)+np.uint64(next_id if total else 0),np.repeat(p.astype(np.uint64),c.astype(np.int64)),int(next_id)+total

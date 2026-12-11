"""Scale-binned conservative candidate search; exact pooled-distance filtering.
CPU reference. Output cap is applied AFTER filtering, per target layer.
"""
import numpy as np
from scipy.spatial import cKDTree


def overlap_neighborhood(xyz, covariance, *, layers=None, k=32, radius=3., batch=256):
    p=np.asarray(xyz,dtype=float); c=np.asarray(covariance,dtype=float)
    if p.ndim!=2 or p.shape[1]!=3 or c.shape!=(len(p),3,3) or not np.isfinite(p).all() or not np.isfinite(c).all():
        raise ValueError('invalid geometry')
    if not isinstance(k,int) or k<1 or not isinstance(batch,int) or batch<1 or not np.isfinite(radius) or radius<=0:
        raise ValueError('invalid settings')
    if not np.allclose(c,c.transpose(0,2,1),rtol=1e-7,atol=1e-14): raise ValueError('non symmetric covariance')
    c=(c+c.transpose(0,2,1))*.5
    eig=np.linalg.eigvalsh(c)
    if np.any(eig<=0): raise ValueError('covariance must be SPD')
    n=len(p); l=np.zeros(n,dtype=int) if layers is None else np.asarray(layers)
    if l.shape!=(n,) or l.dtype.kind not in 'iu' or np.any(l<0): raise ValueError('invalid layers')
    s=np.sqrt(eig[:,-1]); bins=np.floor(np.log2(s)).astype(int)
    groups=[]
    for layer in np.unique(l):
        ids=np.flatnonzero(l==layer); trees=[]
        for b in np.unique(bins[ids]):
            g=ids[bins[ids]==b]; trees.append((g,cKDTree(p[g]),s[g].max()))
        groups.append((layer,trees))
    for start in range(0,n,batch):
        rows=[]; truncated=np.zeros((min(batch,n-start),len(groups)),dtype=bool)
        for i in range(start,min(start+batch,n)):
            for gi,(layer,trees) in enumerate(groups):
                best_b=np.empty(0,dtype=np.int64); best_q=np.empty(0); count=0
                for g,tree,upper in trees:
                    # q <= r² implies ||delta|| <= r sqrt(lambda_max(Ci)+lambda_max(Cj)).
                    bound=np.nextafter(radius*np.hypot(s[i],upper),np.inf)
                    candidates=tree.query_ball_point(p[i],bound)
                    for off in range(0,len(candidates),4096):
                        b=g[np.asarray(candidates[off:off+4096],dtype=int)]; b=b[b!=i]
                        d=p[b]-p[i]; q=np.einsum('ni,ni->n',d,np.linalg.solve(c[b]+c[i],d[...,None])[...,0]); keep=q<=radius**2
                        b,q=b[keep],q[keep]; count+=len(b)
                        b=np.concatenate((best_b,b)); q=np.concatenate((best_q,q)); order=np.lexsort((b,q))[:k]; best_b,best_q=b[order],q[order]
                truncated[i-start,gi]=count>k
                if len(best_b):
                    relation=-1 if layers is None else int(l[i]!=layer)
                    rows.append((np.full(len(best_b),i,dtype=np.int64),best_b,best_q,np.full(len(best_b),relation,dtype=np.int8)))
        edges=tuple(np.concatenate(v) for v in zip(*rows)) if rows else (np.empty(0,dtype=np.int64),np.empty(0,dtype=np.int64),np.empty(0),np.empty(0,dtype=np.int8))
        yield edges,truncated

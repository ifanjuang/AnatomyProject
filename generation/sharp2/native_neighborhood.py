"""Native raster candidates, never inferred from flattened point count.
Coordinates must travel with primitives through filtering/reordering.
Raster adjacency is not evidence of surface connectivity.
"""
import numpy as np
from layer_provenance import native_ids

class NativeGrid:
    def __init__(self, coordinates, shape):
        if len(shape)!=3 or any(not isinstance(v,(int,np.integer)) or v<=0 for v in shape):
            raise ValueError('invalid grid shape')
        self.shape=tuple(map(int,shape))
        if __import__('math').prod(self.shape)>np.iinfo(np.int64).max: raise ValueError('grid too large')
        a=np.asarray(coordinates)
        if a.ndim!=2 or a.shape[1]!=3 or a.dtype.kind not in 'iu' or np.any(a<0) or np.any(a>=self.shape): raise ValueError('invalid native coordinates')
        self.coordinates=a.astype(np.int64,copy=True)
        self.keys=np.ravel_multi_index(self.coordinates.T,self.shape)
        self.order=np.argsort(self.keys,kind='stable'); self.sorted_keys=self.keys[self.order]
        if np.any(np.diff(self.sorted_keys)==0): raise ValueError('duplicate native coordinates; use root provenance before subdivision')

    @classmethod
    def from_layout(cls,count,shape,layout):
        return cls(native_ids(count,grid_shape=shape,layout=layout),shape)

    def edges(self, *, radius=1, batch=4096, cross_layer=True):
        if not isinstance(radius,int) or not 0<=radius<=32 or not isinstance(batch,int) or batch<1: raise ValueError('invalid settings')
        for start in range(0,len(self.keys),batch):
            src=np.arange(start,min(start+batch,len(self.keys))); base=self.coordinates[src]; rows=[]
            for layer in range(self.shape[0]):
                for dy in range(-radius,radius+1):
                    for dx in range(-radius,radius+1):
                        target=base.copy(); target[:,0]=layer; target[:,1]+=dy; target[:,2]+=dx
                        valid=((target>=0)&(target<self.shape)).all(1)
                        if not cross_layer: valid &= base[:,0]==layer
                        a=src[valid]; target=target[valid]
                        keys=np.ravel_multi_index(target.T,self.shape); pos=np.searchsorted(self.sorted_keys,keys)
                        hit=pos<len(self.keys); a,keys,pos=a[hit],keys[hit],pos[hit]
                        hit=self.sorted_keys[pos]==keys; a,b=a[hit],self.order[pos[hit]]; hit=a!=b; a,b=a[hit],b[hit]
                        if len(a): rows.append((a,b,(self.coordinates[a,0]!=self.coordinates[b,0]).astype(np.int8)))
            yield tuple(np.concatenate(v) for v in zip(*rows)) if rows else (np.empty(0,dtype=np.int64),np.empty(0,dtype=np.int64),np.empty(0,dtype=np.int8))


def bhattacharyya(xyz,covariance,source,target):
    """Normalized Gaussian affinity, not opacity or visibility. SPD required."""
    p=np.asarray(xyz,dtype=float); c=np.asarray(covariance,dtype=float); a=np.asarray(source); b=np.asarray(target)
    if p.ndim!=2 or p.shape[1]!=3 or c.shape!=(len(p),3,3) or a.ndim!=1 or a.shape!=b.shape or a.dtype.kind not in 'iu' or b.dtype.kind not in 'iu' or np.any(a<0) or np.any(b<0) or np.any(a>=len(p)) or np.any(b>=len(p)): raise ValueError('invalid geometry or edges')
    ca,cb=c[a],c[b]; d=p[a]-p[b]
    for x in (ca,cb):
        if not np.isfinite(x).all() or not np.allclose(x,x.transpose(0,2,1),rtol=1e-7,atol=1e-14): raise ValueError('invalid covariance')
    if not np.isfinite(d).all(): raise ValueError('invalid positions')
    ca=(ca+ca.transpose(0,2,1))*.5; cb=(cb+cb.transpose(0,2,1))*.5; m=(ca+cb)*.5
    def logdet(x): return 2*np.log(np.diagonal(np.linalg.cholesky(x),axis1=1,axis2=2)).sum(1)
    z=np.linalg.solve(np.linalg.cholesky(m),d[...,None])[...,0]
    dist=(z*z).sum(1)/8+.5*(logdet(m)-.5*(logdet(ca)+logdet(cb)))
    return np.exp(-np.maximum(dist,0))

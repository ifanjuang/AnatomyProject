"""CPU binding classifier for a supplied conforming tetrahedral mesh.
SI coordinates. Regions are explicit nonnegative integer compartment IDs.
Probability bounds control omitted mass, not deformation or appearance error.
"""
from dataclasses import dataclass
import math
import numpy as np

@dataclass(frozen=True)
class Choice:
    mode: str
    owner: int = -1
    neighbor: int = -1
    face: int = -1
    omitted_mass_bound: float = 1.

class Compiler:
    def __init__(self, nodes, tets, regions, leaf_size=16, tol=1e-9):
        x=np.array(nodes,dtype=float,copy=True)
        t=np.asarray(tets)
        r=np.asarray(regions)
        if x.ndim!=2 or x.shape[1]!=3 or not np.isfinite(x).all():
            raise ValueError('Invalid nodes')
        if t.ndim!=2 or t.shape[1]!=4 or not len(t) or t.dtype.kind not in 'iu' or np.any(t<0) or np.any(t>=len(x)):
            raise ValueError('Invalid tets')
        if r.shape!=(len(t),) or r.dtype.kind not in 'iu' or np.any(r<0):
            raise ValueError('Explicit compartment IDs required')
        if type(leaf_size) is not int or leaf_size<1 or not 0<=tol<=1e-6:
            raise ValueError('Invalid search options')
        self.x=x; self.t=t.astype(np.int64,copy=True); self.regions=r.copy(); self.tol=tol
        self.v=x[self.t]; d=(self.v[:,1:]-self.v[:,:1]).transpose(0,2,1)
        if np.any(np.linalg.det(d)<=0) or np.any(np.linalg.cond(d)>1e4):
            raise ValueError('Invalid rest elements')
        self.inv=np.linalg.inv(d)
        self.g=np.concatenate((-self.inv.sum(axis=1)[:,None,:],self.inv),axis=1)
        self.adj=np.full((len(t),4,2),-1,dtype=np.int64)
        faces={}; seen=set()
        for i,ids in enumerate(self.t):
            key=tuple(sorted(ids))
            if key in seen: raise ValueError('Duplicate element')
            seen.add(key)
            for k in range(4):
                key=tuple(sorted(np.delete(ids,k)))
                if key not in faces: faces[key]=(i,k); continue
                j,l=faces[key]
                if self.adj[j,l,0]>=0: raise ValueError('Nonmanifold face')
                # Inward gradients on a shared face must oppose each other.
                a,b=self.g[i,k],self.g[j,l]
                if np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b))>-.999999:
                    raise ValueError('Overlapping face neighbors')
                self.adj[i,k]=(j,l); self.adj[j,l]=(i,k)
        self.lo=self.v.min(axis=1); self.hi=self.v.max(axis=1)
        self.pad=4*tol*np.max(self.hi-self.lo,axis=1)
        self.root=self._build(np.arange(len(t)),leaf_size)
        for a in (self.x,self.t,self.regions,self.v,self.inv,self.g,self.adj,self.lo,self.hi,self.pad): a.flags.writeable=False

    def _build(self,ids,leaf):
        lo=np.min(self.lo[ids]-self.pad[ids,None],axis=0); hi=np.max(self.hi[ids]+self.pad[ids,None],axis=0)
        if len(ids)<=leaf: return (lo,hi,ids,None)
        axis=np.argmax(hi-lo); center=(self.lo[ids,axis]+self.hi[ids,axis])*.5
        order=ids[np.argsort(center,kind='stable')]; m=len(order)//2
        return (lo,hi,self._build(order[:m],leaf),self._build(order[m:],leaf))

    def _candidates(self,p,node):
        lo,hi,a,b=node
        if np.any(p<lo) or np.any(p>hi): return
        if b is None:
            yield from a
        else:
            yield from self._candidates(p,a); yield from self._candidates(p,b)

    def weights(self,p,i):
        w=self.inv[i]@(p-self.v[i,0]); return np.r_[1-w.sum(),w]

    def risks(self,p,s,i):
        w=self.weights(p,i); g=self.g[i]
        sd=np.sqrt(np.einsum('ij,jk,ik->i',g,s,g))
        return np.array([.5*math.erfc(float(z)/math.sqrt(2)) for z in w/sd])

    def classify(self,mean,covariance,region,epsilon=1e-3):
        p=np.asarray(mean,float); s=np.asarray(covariance,float)
        if p.shape!=(3,) or s.shape!=(3,3) or not np.isfinite(p).all() or not np.isfinite(s).all() or not np.allclose(s,s.T,rtol=1e-12,atol=0) or np.any(np.linalg.eigvalsh(s)<=0):
            raise ValueError('Invalid Gaussian')
        if not isinstance(region,(int,np.integer)) or region<0 or not 0<epsilon<1:
            raise ValueError('Invalid region or mass threshold')
        hits=[]; interior=[]
        for i in self._candidates(p,self.root):
            if self.regions[i]!=region: continue
            w=self.weights(p,i)
            if w.min()>=-self.tol:
                hits.append(int(i))
                if w.min()>self.tol: interior.append(int(i))
        if not hits: return Choice('unbound')
        if len(interior)>1 or (interior and len(hits)>1): return Choice('ambiguous')
        i=min(hits); risk=self.risks(p,s,i); a=min(1.,float(risk.sum()))
        if a<=epsilon: return Choice('affine',i,omitted_mass_bound=a)
        best=None
        for k,(j,l) in enumerate(self.adj[i]):
            if j<0 or self.regions[j]!=region: continue
            # Outside the finite pair implies failure of at least one exterior
            # half-space, regardless of which side of the common plane is used.
            b=min(1.,float(np.delete(risk,k).sum()+np.delete(self.risks(p,s,j),l).sum()))
            if b<=epsilon and (best is None or b<best.omitted_mass_bound):
                best=Choice('plane',i,int(j),k,b)
        return best if best is not None else Choice('complex',i)

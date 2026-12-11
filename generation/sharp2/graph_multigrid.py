"""Symmetric matrix-free V-cycle for anchored weighted rectangular graphs.

Piecewise constant prolongation on connected 2x2 aggregates only. Rejected
aggregates receive no coarse correction. Coarse matrices are exactly P.T A P,
including diagonal contributions from edges to unrepresented nodes.
No external solver dependency. The fine system remains authoritative.
"""
import torch
import torch.nn.functional as F
from multiband_fusion import _degree


def apply(anchor, wx, wy, x):
    dx=wx*(x[:,1:]-x[:,:-1]);dy=wy*(x[1:]-x[:-1])
    return anchor*x+F.pad(dx,(1,0))-F.pad(dx,(0,1))+F.pad(dy,(0,0,1,0))-F.pad(dy,(0,0,0,1))


def _sum2(x):
    h,w=x.shape
    return x.reshape(h//2,2,w//2,2).sum((1,3))


class Level:
    def __init__(self,anchor,wx,wy,remaining=12):
        self.anchor,self.wx,self.wy=anchor,wx,wy
        self.diag=anchor+_degree(wx,wy)
        self.child=None
        h,w=anchor.shape
        if min(h,w)<4 or remaining<=1:return
        # Odd borders are intentionally left to fine smoothing, never padded
        # into a physical aggregate. All four internal edges must be positive.
        hh,ww=h//2*2,w//2*2
        mask=(wx[:hh:2,:ww-1:2]>0)&(wx[1:hh:2,:ww-1:2]>0)&(wy[:hh-1:2,:ww:2]>0)&(wy[:hh-1:2,1:ww:2]>0)
        self.mask=mask
        selected=self.prolong(torch.ones_like(mask,dtype=anchor.dtype)).bool()
        # Edges to unrepresented endpoints remain in the diagonal of P.T A P.
        lostx=wx*(selected[:,1:]^selected[:,:-1]);losty=wy*(selected[1:]^selected[:-1])
        mass=_sum2(((anchor+_degree(lostx,losty))*selected)[:hh,:ww])
        cx=wx[:hh,1:ww-1:2].reshape(hh//2,2,ww//2-1).sum(1)*(mask[:,1:]&mask[:,:-1])
        cy=wy[1:hh-1:2,:ww].reshape(hh//2-1,ww//2,2).sum(2)*(mask[1:]&mask[:-1])
        # Dummy inactive coarse nodes have identity, and zero transfer.
        self.child=Level(torch.where(mask,mass,1.),cx,cy,remaining-1)

    def prolong(self,x):
        h,w=self.anchor.shape
        return F.pad((x*self.mask).repeat_interleave(2,0).repeat_interleave(2,1),(0,w%2,0,h%2))

    def restrict(self,x):
        h,w=self.anchor.shape
        return _sum2(x[:h//2*2,:w//2*2])*self.mask

    def matvec(self,x):return apply(self.anchor,self.wx,self.wy,x)

    def cycle(self,rhs):
        # Identical pre/post damped Jacobi gives a symmetric linear operator.
        # For this M-matrix, eigenvalues of D^-1 A lie in (0,2); omega=2/3.
        x=torch.zeros_like(rhs)
        steps=2 if self.child is not None else 12
        for _ in range(steps):x=x+(2/3)*(rhs-self.matvec(x))/self.diag
        if self.child is not None:
            x=x+self.prolong(self.child.cycle(self.restrict(rhs-self.matvec(x))))
            for _ in range(steps):x=x+(2/3)*(rhs-self.matvec(x))/self.diag
        return x

    @property
    def levels(self):return 1 if self.child is None else 1+self.child.levels

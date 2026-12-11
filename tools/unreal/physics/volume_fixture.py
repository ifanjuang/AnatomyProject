"""Uniform conforming tetrahedral fixture, not an anatomical mesher."""
from itertools import permutations
import math
from xpbd_reference import Tet, volume_gradients
from tissue_field import volume_compliance

def build(nx,ny,nz,size,tissue):
    counts=(nx,ny,nz)
    if any(type(n) is not int or n<1 for n in counts) or len(size)!=3 or any(not math.isfinite(v) or v<=0 for v in size):
        raise ValueError("Invalid fixture dimensions")
    def index(i,j,k): return (i*(ny+1)+j)*(nz+1)+k
    p=[(i*size[0]/nx,j*size[1]/ny,k*size[2]/nz)
       for i in range(nx+1) for j in range(ny+1) for k in range(nz+1)]
    masses=[0.]*len(p)
    tets=[]
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                for order in permutations(range(3)):
                    q=[i,j,k]
                    ids=[index(*q)]
                    for axis in order:
                        q[axis]+=1
                        ids.append(index(*q))
                    v,_=volume_gradients([p[a] for a in ids])
                    if v<0:
                        ids[1],ids[2]=ids[2],ids[1]
                        v=-v
                    if v<=1e-15:
                        raise ValueError("Degenerate fixture tetrahedron")
                    tets.append(Tet(tuple(ids),volume_compliance(tissue,v)))
                    for a in ids:
                        masses[a]+=tissue.density*v/4
    return p,masses,tets

"""Small deterministic XPBD reference, SI units, not a production solver."""
from dataclasses import dataclass
import math

def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,s): return tuple(x*s for x in a)
def norm(a): return math.hypot(*a)
def dot(a,b): return math.fsum(x*y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])

def volume_gradients(p):
    a,b,c,d=p
    u,v,w=sub(b,a),sub(c,a),sub(d,a)
    gb,gc,gd=mul(cross(v,w),1/6),mul(cross(w,u),1/6),mul(cross(u,v),1/6)
    return dot(u,gb), (mul(add(add(gb,gc),gd),-1),gb,gc,gd)

ZERO = (0.,0.,0.)

@dataclass(frozen=True)
class Edge:
    a: int
    b: int
    rest: float
    compliance: float
    compression_gain: float = 0.

@dataclass(frozen=True)
class Attachment:
    node: int
    target: tuple
    axes: tuple
    compliance: tuple

@dataclass(frozen=True)
class Tet:
    indices: tuple
    compliance: float

class ReferenceSolver:
    def __init__(self, positions, inverse_mass, edges, reference_gravity=ZERO, tets=()):
        self.x = [tuple(p) for p in positions]
        self.rest = tuple(self.x)
        self.w = tuple(inverse_mass)
        self.edges = tuple(edges)
        self.v = [ZERO]*len(self.x)
        self.g0 = tuple(reference_gravity)
        if not self.x or len(self.x)!=len(self.w):
            raise ValueError("Invalid nodes")
        if any(len(p)!=3 or not all(map(math.isfinite,p)) for p in [*self.x,self.g0]):
            raise ValueError("Invalid vectors")
        if any(not math.isfinite(w) or w<0 for w in self.w):
            raise ValueError("Invalid mass")
        for e in self.edges:
            if not (0<=e.a<len(self.x) and 0<=e.b<len(self.x) and e.a!=e.b and
                    math.isfinite(e.rest) and e.rest>0 and
                    math.isfinite(e.compliance) and e.compliance>=0 and math.isfinite(e.compression_gain) and e.compression_gain>=0):
                raise ValueError("Invalid edge")

        self.tets=[]
        for t in tets:
            ids=tuple(t.indices)
            if len(ids)!=4 or len(set(ids))!=4 or any(type(i) is not int or not 0<=i<len(self.x) for i in ids):
                raise ValueError("Invalid tetrahedron")
            v,_=volume_gradients([self.rest[i] for i in ids])
            if not math.isfinite(v) or v<=1e-15 or not math.isfinite(t.compliance) or t.compliance<0:
                raise ValueError("Degenerate or inverted rest tetrahedron")
            self.tets.append((ids,v,t.compliance))

    def step(self, dt, gravity=None, forces=None, anchors=None, iterations=8, damping=4., attachments=(), min_volume_ratio=0.01):
        if not math.isfinite(dt) or dt<=0 or type(iterations) is not int or iterations<1 or not math.isfinite(damping) or damping<0:
            raise ValueError("Invalid step")
        if not math.isfinite(min_volume_ratio) or not 0<min_volume_ratio<1:
            raise ValueError("Invalid minimum volume ratio")
        gravity = self.g0 if gravity is None else gravity
        forces = {} if forces is None else forces
        anchors = {} if anchors is None else anchors
        for p in [gravity,*forces.values(),*anchors.values()]:
            if len(p)!=3 or not all(map(math.isfinite,p)):
                raise ValueError("Invalid input vector")
        if any(type(i) is not int or not 0<=i<len(self.x) for i in [*forces,*anchors]):
            raise ValueError("Invalid input index")
        if any(self.w[i]!=0 for i in anchors):
            raise ValueError("Only kinematic nodes may be anchored")
        attachments=tuple(attachments)
        for a in attachments:
            if type(a.node) is not int or not 0<=a.node<len(self.x) or self.w[a.node]==0:
                raise ValueError("Invalid attachment node")
            if len(a.axes)!=3 or len(a.compliance)!=3 or any(len(v)!=3 or not all(map(math.isfinite,v)) for v in (a.target,*a.axes)):
                raise ValueError("Invalid attachment frame")
            if any(abs(dot(u,v)-(1 if i==j else 0))>1e-6 for i,u in enumerate(a.axes) for j,v in enumerate(a.axes)):
                raise ValueError("Attachment axes must be orthonormal")
            if any(not math.isfinite(c) or c<0 for c in a.compliance):
                raise ValueError("Invalid attachment compliance")
        old = self.x[:]
        old_v = self.v[:]
        g = sub(gravity,self.g0)
        for i,w in enumerate(self.w):
            if w==0:
                self.x[i]=tuple(anchors.get(i,self.x[i]))
                continue
            a=add(g,mul(forces.get(i,ZERO),w))
            self.v[i]=add(mul(self.v[i],math.exp(-damping*dt)),mul(a,dt))
            self.x[i]=add(self.x[i],mul(self.v[i],dt))
        lam=[0.]*len(self.edges)
        vl=[0.]*len(self.tets)
        al=[[0.]*3 for _ in attachments]
        for _ in range(iterations):
            for j,e in enumerate(self.edges):
                wa,wb=self.w[e.a],self.w[e.b]
                if wa+wb==0:
                    continue
                d=sub(self.x[e.a],self.x[e.b])
                length=norm(d)
                if length<1e-12:
                    d=sub(self.rest[e.a],self.rest[e.b])
                    if norm(d)<1e-12:
                        continue
                    n=mul(d,1/norm(d))
                else:
                    n=mul(d,1/length)
                alpha=e.compliance/(dt*dt)
                c=length-e.rest
                # C = strain displacement plus cubic compression term.
                # This defines a nonlinear constraint energy C^2/(2*compliance).
                derivative=1.
                if c<0 and e.compression_gain:
                    q=c/e.rest
                    derivative=1+3*e.compression_gain*q*q
                    c*=1+e.compression_gain*q*q
                n=mul(n,derivative)
                dl=(-c-alpha*lam[j])/((wa+wb)*derivative**2+alpha)
                lam[j]+=dl
                self.x[e.a]=add(self.x[e.a],mul(n,wa*dl))
                self.x[e.b]=sub(self.x[e.b],mul(n,wb*dl))
            for j,(ids,rest,compliance) in enumerate(self.tets):
                v,grads=volume_gradients([self.x[i] for i in ids])
                alpha=compliance/(dt*dt)
                denom=math.fsum(self.w[i]*dot(g,g) for i,g in zip(ids,grads))
                if denom<=1e-30:
                    continue
                dl=(-(v-rest)-alpha*vl[j])/(denom+alpha)
                vl[j]+=dl
                for i,g in zip(ids,grads):
                    self.x[i]=add(self.x[i],mul(g,self.w[i]*dl))
            for j,a in enumerate(attachments):
                i=a.node
                for k,axis in enumerate(a.axes):
                    c=dot(sub(self.x[i],a.target),axis)
                    alpha=a.compliance[k]/(dt*dt)
                    dl=(-c-alpha*al[j][k])/(self.w[i]+alpha)
                    al[j][k]+=dl
                    self.x[i]=add(self.x[i],mul(axis,self.w[i]*dl))
        # Transactional rejection, not a collision or inversion barrier.
        # Caller may retry with smaller substeps and interpolated anchors.
        if any(not all(map(math.isfinite,p)) for p in self.x) or any(
                volume_gradients([self.x[i] for i in ids])[0]<rest*min_volume_ratio
                for ids,rest,_ in self.tets):
            self.x=old
            self.v=old_v
            raise FloatingPointError("Unsafe deformation: step rejected")
        self.v=[mul(sub(p,q),1/dt) for p,q in zip(self.x,old)]
        return tuple(self.x)

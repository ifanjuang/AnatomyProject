"""Small, deterministic CPU oracle for a mechanically compatible Gaussian LOD forest.

Not a photometric decimator or production runtime. A node stores geometric
moments and a finite k-sigma envelope, not a renderable opacity/SH payload.
Source IDs are uint64 values scoped to an explicitly identified source asset.
"""
from dataclasses import dataclass
import numpy as np

MAX_REFERENCE_SPLATS=16384


@dataclass(frozen=True)
class Node:
    children: tuple
    source_id: int | None
    key: tuple
    weight: float
    mean: np.ndarray
    covariance: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    count: int


@dataclass(frozen=True)
class Forest:
    nodes: tuple
    roots: tuple
    leaf_count: int
    sigma: float
    source_sha256: str


def _bounds(mean,cov,sigma):
    d=sigma*np.sqrt(np.diag(cov))
    return mean-d,mean+d


def merge_moments(a,b):
    """Fixed positive weights. Exact first/second mixture moments in FP64."""
    w=a.weight+b.weight
    if not np.isfinite(w) or w<=0:
        raise ValueError("Invalid accumulated weight")
    p,q=a.weight/w,b.weight/w
    d=b.mean-a.mean
    mean=a.mean+q*d
    cov=p*a.covariance+q*b.covariance+p*q*np.outer(d,d)
    if not np.isfinite(mean).all() or not np.isfinite(cov).all():
        raise ValueError("Nonfinite parent moments")
    return w,mean,cov


def build_forest(means,covariances,weights,source_ids,mechanical_keys,source_sha256,*,sigma=3.):
    """Keys are (motion_domain, exact_affine_owner, layer, semantic_region).

    A negative component means unknown: never merge that splat. Equal
    semantic regions alone are insufficient. The caller must attest that
    equal nonnegative keys actually share the same affine transformation.
    Static data can use an explicitly attested identity motion domain.
    The original leaves retain source row order and are never overwritten.
    """
    if (not isinstance(source_sha256,str) or len(source_sha256)!=64 or
            any(c not in "0123456789abcdef" for c in source_sha256)):
        raise ValueError("Expected lowercase source SHA256")
    x=np.asarray(means,dtype=np.float64)
    s=np.asarray(covariances,dtype=np.float64)
    w=np.asarray(weights,dtype=np.float64)
    ids=np.asarray(source_ids)
    keys=np.asarray(mechanical_keys)
    if (x.ndim!=2 or x.shape[1]!=3 or not 1<=len(x)<=MAX_REFERENCE_SPLATS):
        raise ValueError("Invalid size for CPU reference")
    n=len(x)
    if (s.shape!=(n,3,3) or w.shape!=(n,) or ids.shape!=(n,)
            or ids.dtype.kind!="u" or ids.dtype.itemsize!=8
            or len(np.unique(ids))!=n or keys.shape!=(n,4) or keys.dtype.kind!="i"
            or not np.isfinite(x).all() or not np.isfinite(s).all()
            or not np.isfinite(w).all() or np.any(w<=0)
            or not np.isfinite(sigma) or sigma<=0):
        raise ValueError("Invalid Gaussian fields")
    if (not np.allclose(s,s.transpose(0,2,1),rtol=1e-10,atol=0)
            or np.any(np.linalg.eigvalsh(s)<=0)):
        raise ValueError("Covariances must be symmetric positive definite")
    nodes=[]
    groups={}
    roots=[]
    for i in range(n):
        k=tuple(map(int,keys[i]))
        lo,hi=_bounds(x[i],s[i],sigma)
        if not np.isfinite([lo,hi]).all():
            raise ValueError("Nonfinite leaf envelope")
        nodes.append(Node((),int(ids[i]),k,float(w[i]),x[i].copy(),s[i].copy(),lo,hi,1))
        if min(k)<0:
            roots.append(i)
        else:
            groups.setdefault(k,[]).append(i)

    def partition(rows):
        if len(rows)==1:
            return rows[0]
        p=x[rows]
        axis=int(np.argmax(np.ptp(p,axis=0)))
        ordered=sorted(rows,key=lambda i:(x[i,axis],int(ids[i])))
        mid=len(ordered)//2
        l,r=partition(ordered[:mid]),partition(ordered[mid:])
        a,b=nodes[l],nodes[r]
        mass,mean,cov=merge_moments(a,b)
        lo,hi=_bounds(mean,cov,sigma)
        lo=np.minimum(lo,np.minimum(a.lower,b.lower))
        hi=np.maximum(hi,np.maximum(a.upper,b.upper))
        if not np.isfinite([lo,hi]).all():
            raise ValueError("Nonfinite parent envelope")
        node=len(nodes)
        nodes.append(Node((l,r),None,a.key,mass,mean,cov,lo,hi,a.count+b.count))
        return node

    for k in sorted(groups):
        roots.append(partition(groups[k]))
    return Forest(tuple(nodes),tuple(roots),n,float(sigma),source_sha256)


def source_ids_for(forest,node_id):
    """Enumerate descendants on demand; no duplicated membership arrays."""
    if type(node_id) is not int or not 0<=node_id<len(forest.nodes):
        raise ValueError("Invalid hierarchy node")
    stack=[node_id]
    out=[]
    while stack:
        node=forest.nodes[stack.pop()]
        if node.children:
            stack.extend(reversed(node.children))
        else:
            out.append(node.source_id)
    return tuple(out)


def affine_node(node,F,t):
    """Transport moments and bound all descendant k-sigma envelopes.

    Valid only for an affine transform common to the entire node.
    The AABB transform is conservative for its finite rest envelope,
    not for infinite Gaussian tails or a non-affine deformation.
    """
    F,t=np.asarray(F,dtype=float),np.asarray(t,dtype=float)
    if (F.shape!=(3,3) or t.shape!=(3,) or not np.isfinite(F).all()
            or not np.isfinite(t).all() or np.linalg.det(F)<=0):
        raise ValueError("Invalid affine transport")
    mean=F@node.mean+t
    cov=F@node.covariance@F.T
    center=node.lower+(node.upper-node.lower)*.5
    extent=(node.upper-node.lower)*.5
    c=F@center+t
    e=np.abs(F)@extent
    if not np.isfinite([mean,c-e,c+e]).all() or not np.isfinite(cov).all():
        raise ValueError("Nonfinite transport")
    return mean,cov,c-e,c+e


def select_cut(forest,errors_px,resident,force_fine,threshold_px):
    """One exact-cover cut for all views; error arrays are external evidence.

    errors_px shape (views,nodes), qualified projected errors for parent
    render payloads. +inf means unavailable/rejected. Geometry moments
    alone do not authorize a coarse node. resident must attest payload
    availability AND qualification. force_fine is a leaf mask (interaction,
    silhouette, etc.). No hard budget overrides the quality gate. Missing
    qualified data raises rather than silently dropping source splats.
    """
    m=len(forest.nodes)
    errors=np.asarray(errors_px,dtype=float)
    resident=np.asarray(resident)
    fine=np.asarray(force_fine)
    if (errors.ndim!=2 or errors.shape[1]!=m or errors.shape[0]<1
            or np.isnan(errors).any() or np.any(errors<0)
            or resident.shape!=(m,) or resident.dtype.kind!="b"
            or fine.shape!=(forest.leaf_count,) or fine.dtype.kind!="b"
            or not np.isfinite(threshold_px) or threshold_px<0):
        raise ValueError("Invalid selection inputs")
    blocked=np.zeros(m,bool)
    blocked[:forest.leaf_count]=fine
    for i in range(forest.leaf_count,m):
        blocked[i]=any(blocked[j] for j in forest.nodes[i].children)
    cut=[]
    stack=list(reversed(forest.roots))
    while stack:
        i=stack.pop()
        node=forest.nodes[i]
        if not node.children:
            if not resident[i]:
                raise RuntimeError("Missing qualified leaf payload")
            cut.append(i)
        elif resident[i] and not blocked[i] and np.all(errors[:,i]<=threshold_px):
            cut.append(i)
        else:
            stack.extend(reversed(node.children))
    return tuple(cut)

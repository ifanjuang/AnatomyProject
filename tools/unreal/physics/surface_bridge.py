"""CPU surface transfer in one shared rest coordinate frame (meters).
Consumes explicit face/barycentric correspondences; never guesses ownership.
The normal stretch is a supplied model assumption, not measured by a triangle.
"""
from dataclasses import dataclass
import numpy as np


def basis(vertices):
    edges = vertices[:,1:]-vertices[:,:1]
    cross = np.cross(edges[:,0],edges[:,1])
    area = np.linalg.norm(cross,axis=1)
    with np.errstate(divide='ignore',invalid='ignore'):
        normal = cross/area[:,None]
    return np.concatenate((edges,normal[:,None,:]),axis=1).transpose(0,2,1),area


@dataclass(frozen=True, eq=False)
class SurfaceBinding:
    nodes: np.ndarray
    faces: np.ndarray
    inverse_basis: np.ndarray
    centers: np.ndarray
    owners: np.ndarray


def compile_surface(nodes,faces,centers,face_ids,barycentric,confidence,*,
                    max_offset_m,min_confidence=.7,bary_tolerance=.002):
    x,p=np.array(nodes,dtype=float,copy=True),np.array(centers,dtype=float,copy=True)
    f,ids=np.asarray(faces),np.asarray(face_ids)
    w,c=np.asarray(barycentric,float),np.asarray(confidence,float)
    if x.ndim!=2 or x.shape[1]!=3 or p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(x).all() or not np.isfinite(p).all():
        raise ValueError('Invalid rest coordinates')
    if f.ndim!=2 or f.shape[1]!=3 or not len(f) or f.dtype.kind not in 'iu' or np.any(f<0) or np.any(f>=len(x)):
        raise ValueError('Invalid triangle indices')
    if ids.shape!=(len(p),) or ids.dtype.kind!='i' or np.any(ids< -1) or np.any(ids>=len(f)) or w.shape!=(len(p),3) or c.shape!=(len(p),):
        raise ValueError('Invalid correspondence arrays')
    if not (np.isfinite(max_offset_m) and max_offset_m>0 and 0<=min_confidence<=1 and 0<=bary_tolerance<=.01):
        raise ValueError('Invalid acceptance limits')
    if not np.isfinite(c).all() or np.any((c<0)|(c>1)):
        raise ValueError('Invalid confidence')
    f=f.astype(np.int64,copy=True)
    b,area=basis(x[f])
    if not np.isfinite(b).all() or np.any(area<=0):
        raise ValueError('Degenerate rest triangle')
    # Check dimensionless tangential conditioning, not meter-dependent 3D basis.
    if np.any(np.linalg.cond(b[:,:,:2])>1e4):
        raise ValueError('Ill-conditioned rest triangle')
    inv=np.linalg.inv(b)
    owners=np.full(len(p),-1,dtype=np.int64)
    eligible=(ids>=0)&(c>=min_confidence)&np.isfinite(w).all(axis=1)&(w.min(axis=1)>=-bary_tolerance)&(np.abs(w.sum(axis=1)-1)<=bary_tolerance)
    idx=np.flatnonzero(eligible)
    if len(idx):
        weights=np.maximum(w[idx],0)
        weights/=weights.sum(axis=1,keepdims=True)
        anchor=np.einsum('ni,nij->nj',weights,x[f[ids[idx]]])
        accepted=np.linalg.norm(p[idx]-anchor,axis=1)<=max_offset_m
        owners[idx[accepted]]=ids[idx[accepted]]
    for a in (x,f,inv,p,owners): a.flags.writeable=False
    return SurfaceBinding(x,f,inv,p,owners)


@dataclass(frozen=True, eq=False)
class SurfaceFrame:
    binding: SurfaceBinding
    origins: np.ndarray
    gradients: np.ndarray
    valid: np.ndarray


def evaluate_surface(binding,nodes,normal_stretch=1.,min_stretch=.05,max_stretch=20.):
    x=np.asarray(nodes,float)
    h=np.broadcast_to(np.asarray(normal_stretch,float),(len(binding.faces),))
    if x.shape!=binding.nodes.shape or not np.isfinite(h).all() or np.any(h<=0) or not (np.isfinite(min_stretch) and np.isfinite(max_stretch) and 0<min_stretch<=1<=max_stretch):
        raise ValueError('Invalid frame input')
    v=x[binding.faces]
    valid=np.isfinite(v).all(axis=(1,2))
    f=np.broadcast_to(np.eye(3),binding.inverse_basis.shape).copy()
    origins=binding.nodes[binding.faces[:,0]].copy()
    for i in np.flatnonzero(valid):
        with np.errstate(over='ignore',invalid='ignore'):
            b,_=basis(v[i:i+1]); b[0,:,2]*=h[i]
            a=b[0]@binding.inverse_basis[i]
        if not np.isfinite(a).all():
            valid[i]=False; continue
        try:
            s=np.linalg.svd(a,compute_uv=False)
            if s[-1]<min_stretch or s[0]>max_stretch or np.linalg.det(a)<=0:
                valid[i]=False; continue
        except np.linalg.LinAlgError:
            valid[i]=False; continue
        f[i],origins[i]=a,v[i,0]
    for a in (origins,f,valid): a.flags.writeable=False
    return SurfaceFrame(binding,origins,f,valid)


def map_surface(binding,frame):
    if frame.binding is not binding:
        raise ValueError('Frame belongs to another binding')
    p=binding.centers.copy()
    valid=binding.owners>=0
    idx=np.flatnonzero(valid)
    valid[idx]=frame.valid[binding.owners[idx]]
    idx=np.flatnonzero(valid); e=binding.owners[idx]
    with np.errstate(over='ignore',invalid='ignore'):
        q=frame.origins[e]+np.einsum('nij,nj->ni',frame.gradients[e],p[idx]-binding.nodes[binding.faces[e,0]])
    finite=np.isfinite(q).all(axis=1)
    p[idx[finite]]=q[finite]
    valid[idx[~finite]]=False
    return p,valid

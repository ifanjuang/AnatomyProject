"""CPU affine tetrahedron reference; SI, column-vector convention.
Compile uses externally assigned owning elements; -1 is explicitly unbound.
Runtime shares F per element, not per Gaussian. No extrapolation by default.
"""
from dataclasses import dataclass
import numpy as np

UNBOUND = np.uint32(0xffffffff)


def basis(vertices):
    return (vertices[:, 1:] - vertices[:, :1]).swapaxes(1, 2)


@dataclass(frozen=True)
class TetBinding:
    nodes: np.ndarray
    tets: np.ndarray
    inv_rest: np.ndarray
    centers: np.ndarray
    owners: np.ndarray


def compile_binding(nodes, tets, centers, owners, tolerance=1e-8, max_condition=1e4):
    x, p = (np.array(a, dtype=np.float64, copy=True) for a in (nodes, centers))
    t, ids = np.asarray(tets), np.asarray(owners)
    if x.ndim != 2 or x.shape[1] != 3 or p.ndim != 2 or p.shape[1] != 3:
        raise ValueError('Expected N x 3 coordinates')
    if not np.isfinite(x).all() or not np.isfinite(p).all():
        raise ValueError('Nonfinite rest coordinates')
    if t.ndim != 2 or t.shape[1] != 4 or t.dtype.kind not in 'iu' or not len(t) or len(t) >= int(UNBOUND):
        raise ValueError('Invalid tetrahedral connectivity')
    if np.any(t < 0) or np.any(t >= len(x)):
        raise ValueError('Invalid node index')
    if ids.shape != (len(p),) or ids.dtype.kind not in 'iu' or np.any(ids < -1) or np.any(ids >= len(t)):
        raise ValueError('Invalid owner index')
    if not np.isfinite(tolerance) or not 0 <= tolerance <= 1e-5 or not np.isfinite(max_condition) or max_condition < 1:
        raise ValueError('Invalid validation thresholds')
    t = t.astype(np.int64, copy=True)
    dm = basis(x[t])
    if np.any(np.linalg.det(dm) <= 0) or np.any(np.linalg.cond(dm) > max_condition):
        raise ValueError('Inverted or ill-conditioned rest element')
    inv = np.linalg.inv(dm)
    bound = ids >= 0
    e = ids[bound].astype(np.int64)
    w = np.einsum('nij,nj->ni', inv[e], p[bound]-x[t[e,0]])
    if np.any(w < -tolerance) or np.any(w.sum(axis=1) > 1+tolerance):
        raise ValueError('Center outside assigned element; surface binding required')
    packed = np.full(len(p), UNBOUND, dtype='<u4')
    packed[bound] = e
    for a in (x,t,inv,p,packed):
        a.flags.writeable = False
    return TetBinding(x,t,inv,p,packed)


@dataclass(frozen=True)
class TetFrame:
    origins: np.ndarray
    gradients: np.ndarray
    valid: np.ndarray


def evaluate_frame(binding, nodes, min_stretch=.05, max_stretch=20.):
    x = np.asarray(nodes, dtype=np.float64)
    if x.shape != binding.nodes.shape or not (np.isfinite(min_stretch) and np.isfinite(max_stretch) and 0 < min_stretch <= 1 <= max_stretch):
        raise ValueError('Invalid frame input')
    verts = x[binding.tets]
    valid = np.isfinite(verts).all(axis=(1,2))
    f = np.broadcast_to(np.eye(3), binding.inv_rest.shape).copy()
    origins = binding.nodes[binding.tets[:,0]].copy()
    for i in np.flatnonzero(valid):
        with np.errstate(over='ignore', invalid='ignore'):
            a = basis(verts[i:i+1])[0] @ binding.inv_rest[i]
        if not np.isfinite(a).all():
            valid[i] = False
            continue
        try:
            u,s,vt = np.linalg.svd(a)
            if np.linalg.det(u @ vt) <= 0 or s[-1] < min_stretch or s[0] > max_stretch:
                valid[i] = False
                continue
        except np.linalg.LinAlgError:
            valid[i] = False
            continue
        f[i], origins[i] = a, verts[i,0]
    return TetFrame(origins,f,valid)


def map_centers(binding, frame):
    """CPU sample evaluation; unbound/invalid centers remain at rest."""
    p = binding.centers.copy()
    valid = binding.owners != UNBOUND
    idx = np.flatnonzero(valid)
    e = binding.owners[idx].astype(np.int64)
    valid[idx] = frame.valid[e]
    idx = np.flatnonzero(valid)
    e = binding.owners[idx].astype(np.int64)
    p[idx] = frame.origins[e] + np.einsum('nij,nj->ni', frame.gradients[e], p[idx]-binding.nodes[binding.tets[e,0]])
    return p, valid

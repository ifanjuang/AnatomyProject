"""CPU reference: source-local SI units, column vectors, linear covariance.
No renderer or solver dependency. Invalid samples return rest pose and a mask.
NumPy is required only in this isolated lab module.
"""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Deformed:
    centers: np.ndarray
    covariance: np.ndarray
    rotation: np.ndarray
    valid: np.ndarray


def transport(rest_centers, rest_covariance, centers, gradients, valid=None,
              min_stretch=.05, max_stretch=20.):
    p, s, q, f = (np.asarray(a, dtype=np.float64) for a in
                  (rest_centers, rest_covariance, centers, gradients))
    n = len(p) if p.ndim == 2 else -1
    if p.shape != (n, 3) or q.shape != p.shape or s.shape != (n, 3, 3) or f.shape != s.shape:
        raise ValueError('Expected source-order N x 3 centers and N x 3 x 3 matrices')
    if not (np.isfinite(min_stretch) and np.isfinite(max_stretch) and 0 < min_stretch <= 1 <= max_stretch):
        raise ValueError('Invalid stretch bounds')
    if not np.isfinite(p).all() or not np.isfinite(s).all():
        raise ValueError('Nonfinite rest data')
    if not np.allclose(s, s.swapaxes(-1,-2), rtol=1e-10, atol=0) or np.any(np.linalg.eigvalsh(s) <= 0):
        raise ValueError('Rest covariance must be symmetric positive definite')
    mask = np.ones(n, dtype=bool) if valid is None else np.asarray(valid)
    if mask.shape != (n,) or mask.dtype != np.bool_:
        raise ValueError('Expected boolean source-order validity mask')
    mask = mask & np.isfinite(q).all(axis=1) & np.isfinite(f).all(axis=(1,2))
    out_p, out_s = p.copy(), s.copy()
    out_r = np.broadcast_to(np.eye(3), s.shape).copy()
    for i in np.flatnonzero(mask):
        # Reference only: independent SVD lets one bad sample fail locally.
        try:
            u, stretch, vt = np.linalg.svd(f[i])
            r = u @ vt
            if np.linalg.det(r) <= 0 or stretch[-1] < min_stretch or stretch[0] > max_stretch:
                mask[i] = False
                continue
            with np.errstate(over='ignore', invalid='ignore'):
                c = f[i] @ s[i] @ f[i].T
                c = .5*c + .5*c.T
            if not np.isfinite(c).all() or np.any(np.linalg.eigvalsh(c) <= 0):
                mask[i] = False
                continue
        except np.linalg.LinAlgError:
            mask[i] = False
            continue
        out_p[i], out_s[i], out_r[i] = q[i], c, r
    return Deformed(out_p, out_s, out_r, mask)


def rest_view_direction(rotation, direction):
    """Use the renderer's original direction sign convention, unchanged."""
    r, d = np.asarray(rotation), np.asarray(direction)
    if r.shape[-2:] != (3,3) or d.shape != r.shape[:-2]+(3,):
        raise ValueError('Direction/rotation shape mismatch')
    return np.einsum('...ji,...j->...i', r, d)

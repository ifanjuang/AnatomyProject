"""Relief of a FLAME head from a dense face depth, and robust median over photos (9F, experimental).

Pure numpy/scipy. The caller supplies the mesh, the per-vertex depth residuals
measured on a photo (for example from a Face Anything depth map aligned to the
mesh) and the region vertex indices; no FLAME resource ships with this module.

Two steps used by the head worker:

1. ``ray_relief``: move vertices along their camera rays only, so the head's
   projection on the photo is unchanged. Measured vertices follow the depth
   residual, the rest is smoothed by a mesh Laplacian, each eye (eyeball and
   nearby lid ring) moves as one block, and the displacement is clipped.
2. ``median_relief``: per-vertex median of the relief vectors from several
   photos, rejecting a photo on a zone where it is far from the median, then
   smoothing the effect of the rejection so no step appears at zone borders.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve


def mesh_laplacian(faces, n_vertices):
    """Combinatorial graph Laplacian of a triangle mesh (sparse CSR, n x n)."""
    f = np.asarray(faces)
    if f.ndim != 2 or f.shape[1] != 3 or f.min() < 0 or f.max() >= n_vertices:
        raise ValueError("faces must be (m, 3) indices into the vertices")
    e = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0)
    w = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n_vertices, n_vertices))
    w = (w + w.T).tocsr()
    return (sparse.diags(np.asarray(w.sum(1)).ravel()) - w).tocsr()


def eye_blocks(vertices, eyeballs, eye_regions, radius_factor=1.5):
    """Vertex blocks that move rigidly: each eyeball plus region vertices near it."""
    v = np.asarray(vertices, np.float64)
    out = []
    for ball, reg in zip(eyeballs, eye_regions):
        ball, reg = np.asarray(ball, int), np.asarray(reg, int)
        c = v[ball].mean(0)
        r = np.linalg.norm(v[ball] - c, axis=1).max()
        near = reg[np.linalg.norm(v[reg] - c, axis=1) < radius_factor * r]
        out.append((ball, np.union1d(ball, near)))
    return out


def ray_relief(vertices, residual, measured, laplacian, *, blocks=(), smoothing=1.5,
               clip=0.025, strength=1.0, prior=2e-3):
    """Displace camera-space vertices along their rays by a smoothed depth residual.

    vertices: (n, 3) camera-space points, z > 0. residual: (n,) target minus
    current depth (metres) where measured. Returns (new_vertices, dz).
    """
    x = np.asarray(vertices, np.float64)
    res = np.asarray(residual, np.float64)
    m = np.asarray(measured, bool)
    n = len(x)
    if x.shape != (n, 3) or res.shape != (n,) or m.shape != (n,) or laplacian.shape != (n, n):
        raise ValueError("shape mismatch")
    if not np.all(x[:, 2] > 0):
        raise ValueError("vertices must be in front of the camera")
    if not 0 <= strength <= 1 or clip <= 0 or smoothing < 0:
        raise ValueError("invalid relief parameters")
    w = (m & np.isfinite(res)).astype(np.float64)
    b = w * np.nan_to_num(res)
    a = (sparse.diags(w + prior) + smoothing * laplacian).tocsr()
    dz = spsolve(a.tocsc(), b)
    fixed = np.zeros(n, bool)
    for ball, block in blocks:
        around = np.setdiff1d(block, ball)
        dz[block] = np.median(dz[around if len(around) else ball])
        fixed[block] = True
    if fixed.any():
        free = ~fixed
        dz[free] = spsolve(a[free][:, free].tocsc(), b[free] - a[free][:, fixed] @ dz[fixed])
    dz = np.clip(dz, -clip, clip) * strength
    return x * ((x[:, 2] + dz) / x[:, 2])[:, None], dz


def median_relief(reliefs, zones, laplacian, *, reject_mm=0.8, seam_smoothing=3.0):
    """Robust per-vertex median of relief vectors from several photos.

    reliefs: (k, n, 3) displacement of the same rest head, one per photo, in a
    common frame (metres). zones: {name: vertex indices}. On each zone a photo
    whose median distance to the median exceeds max(reject_mm, 2 x the zones'
    median distance) is ignored there. Needs k >= 3 to reject anything.
    Returns (median (n, 3), report).
    """
    rs = np.asarray(reliefs, np.float64)
    if rs.ndim != 3 or rs.shape[2] != 3 or len(rs) < 1:
        raise ValueError("reliefs must be (k, n, 3)")
    k, n, _ = rs.shape
    base = np.median(rs, 0)
    report = {"photos": k, "distances_mm": {}, "rejected": []}
    if k < 3:
        return base, report
    keep = np.ones((k, n), bool)
    for name, idx in zones.items():
        idx = np.asarray(idx, int)
        d = np.array([np.median(np.linalg.norm(rs[j, idx] - base[idx], axis=1)) for j in range(k)])
        report["distances_mm"][name] = (1000 * d).round(3).tolist()
        for j in np.where(d > max(reject_mm / 1000, 2 * np.median(d)))[0]:
            keep[j, idx] = False
            report["rejected"].append([int(j), name])
    if not report["rejected"]:
        return base, report
    med = np.nanmedian(np.where(keep[..., None], rs, np.nan), 0)
    a = (sparse.eye(n) + seam_smoothing * laplacian).tocsc()
    delta = med - base
    return base + np.stack([spsolve(a, delta[:, j]) for j in range(3)], 1), report

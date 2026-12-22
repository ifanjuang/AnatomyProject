"""Raccord du corps MHR (SAM-3D-Body) a la tete FLAME, texture = photo la ou elle le voit. Utilise par render_heads.py quand CORPS=1."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import numpy as np, cv2
from scipy import ndimage as ndi, sparse
from scipy.spatial import cKDTree
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
def zbuf(X, p, f, h, w):
    zf = np.full((h, w), np.inf)
    for tri in f:
        q = p[tri]; x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, [w, h])
        if x1 <= x0 or y1 <= y0: continue
        a, b_, c_ = q[0], q[1] - q[0], q[2] - q[0]; dt = b_[0]*c_[1] - b_[1]*c_[0]
        if abs(dt) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) - a[0], np.arange(y0, y1) - a[1]); u = (gx*c_[1] - gy*c_[0]) / dt; v = (b_[0]*gy - b_[1]*gx) / dt
        zz = X[tri[0], 2]*(1-u-v) + X[tri[1], 2]*u + X[tri[2], 2]*v; m = (u >= -.02) & (v >= -.02) & (u + v <= 1.02); s = zf[y0:y1, x0:x1]; s[m] = np.minimum(s[m], zz[m])
    return zf
def construire(npz, camf, ff):
    D = np.load(npz); C = np.load(camf); X = C['Xc'].astype(np.float64); K = C['K'].astype(np.float64)
    B = D['V'].astype(np.float64); f = np.load((_ch.CODE + '/tete/mhr_lod1_faces.npy')).astype(int)
    k = float(D['k']); seg = D['seg']; h, w = seg.shape; K2 = K.copy(); K2[:2] *= k
    pj = lambda Y: (lambda q: q[:, :2] / q[:, 2:])(Y @ K2.T)
    zh, zb = zbuf(X, pj(X), ff, h, w), zbuf(B, pj(B), f, h, w)
    both = np.isfinite(zh) & np.isfinite(zb) & ndi.binary_erosion(seg == 3, iterations=3)
    s = float(np.median(zh[both] / zb[both])) if both.sum() > 200 else 1.
    B *= s; zb = zb * s        # homothetie depuis la camera : projection inchangee, profondeur calee sur la tete
    # retire la tete MHR, garde le cou
    lo, hi = X.min(0), X.max(0); c = X.mean(0); d, _ = cKDTree(X).query(B)
    up = unit(X[np.argsort(X[:, 1])[:300]].mean(0) - X[np.argsort(X[:, 1])[-300:]].mean(0))
    hgt = (B - c) @ up; size = np.ptp((X - c) @ up)
    head = (hgt > -.22 * size) & (d < .045) | (hgt > .0) & (np.linalg.norm(B - c, axis=1) < .75 * size)
    p = pj(B); H0, W0 = D['hw']
    below = p[:, 1] > h + .02 * h
    f2 = f[~head[f].all(1) & ~below[f].any(1)]
    t = B[f2]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); vn = np.zeros_like(B)
    for i in range(3): np.add.at(vn, f2[:, i], fn)
    vn = unit(vn); facing = -(vn * unit(B)).sum(1)
    if np.median(facing[B[:, 2] < np.median(B[:, 2])]) < 0: vn, facing = -vn, -facing
    q = np.round(p).astype(int); ins = (q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h); qq = np.clip(q, 0, [w-1, h-1])
    person = ndi.binary_erosion((seg > 0) & (seg != 4), iterations=2)
    vis = ins & person[qq[:, 1], qq[:, 0]] & (facing > .2) & (B[:, 2] < zb[qq[:, 1], qq[:, 0]] + .02)
    lin = (D['rgb'].astype(np.float32) / 255) ** 2.2
    col = np.zeros((len(B), 3)); col[vis] = lin[qq[vis, 1], qq[vis, 0]]
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); n = len(B)
    A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A = ((A + A.T) > 0).astype(float)
    known = vis.copy()
    for _ in range(400):
        if known.all(): break
        den = A @ known.astype(float); new = ~known & (den > 0)
        if not new.any(): break
        col[new] = (A @ (col * known[:, None]))[new] / den[new, None]; known |= new
    sk = ndi.binary_erosion(seg == 3, iterations=3); peau = np.median(lin[sk], 0) if sk.sum() > 100 else None
    return dict(peau=peau, V=B, f=f2, pix=p, col=col, vis=vis.astype(float), lin=lin, echelle=s)
def rasteriser(Bd, V, P2, zb, N):
    z = np.full((N, N), -1e9); px = np.zeros((N, N, 2)); nr = np.zeros((N, N, 3)); cv_ = np.zeros((N, N, 3)); vs = np.zeros((N, N))
    f = Bd['f']; tv = V[f]; fn = np.cross(tv[:, 1] - tv[:, 0], tv[:, 2] - tv[:, 0]); vn = np.zeros_like(V)
    for c in range(3): np.add.at(vn, f[:, c], fn)
    vn = unit(vn)
    if vn[V[:, 2] > np.quantile(V[f.ravel(), 2], .9)][:, 2].mean() < 0: vn = -vn
    for tri in f:
        q = P2[tri]; x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, N)
        if x1 <= x0 or y1 <= y0: continue
        a, b_, c_ = q[0], q[1] - q[0], q[2] - q[0]; dt = b_[0]*c_[1] - b_[1]*c_[0]
        if abs(dt) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - a[0], np.arange(y0, y1) + .5 - a[1]); u = (gx*c_[1] - gy*c_[0]) / dt; v = (b_[0]*gy - b_[1]*gx) / dt
        b3 = np.stack([1-u-v, u, v], -1); zz = b3 @ V[tri, 2]; m = (b3 >= -1e-6).all(-1) & (zz > z[y0:y1, x0:x1])
        if not m.any(): continue
        z[y0:y1, x0:x1][m] = zz[m]; bm = b3[m]; px[y0:y1, x0:x1][m] = bm @ Bd['pix'][tri]; nr[y0:y1, x0:x1][m] = bm @ vn[tri]; cv_[y0:y1, x0:x1][m] = bm @ Bd['col'][tri]; vs[y0:y1, x0:x1][m] = bm @ Bd['vis'][tri]
    show = (z > -1e8) & (z > zb); xy = [px[show][:, 1], px[show][:, 0]]
    ph = np.stack([ndi.map_coordinates(Bd['lin'][..., j], xy, order=1, mode='nearest') for j in range(3)], 1)
    t_ = np.clip((vs[show] - .5) * 2.5, 0, 1)[:, None]
    return dict(m=show, c=ph * t_ + cv_[show] * (1 - t_), n=unit(nr[show]), z=z)

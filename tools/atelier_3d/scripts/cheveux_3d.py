"""Coque de cheveux : pointmap Sapiens2 (cale en profondeur sur FLAME) + texture photo + teinte du cuir chevelu. Utilise par render_heads.py quand CHEVEUX=1."""
import numpy as np, cv2
from scipy import ndimage as ndi
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
def construire(npz, camf, f, scalp_ids, pas=5):
    D = np.load(npz); C = np.load(camf); X = C['Xc'].astype(np.float64); K = C['K'].astype(np.float64)
    k = float(D['k']); K2 = K.copy(); K2[0, 2] -= D['xy'][0]; K2[1, 2] -= D['xy'][1]; K2[:2] *= k
    seg = D['seg']; h, w = seg.shape; al = D['alpha'].astype(np.float32); z = D['z']; hair = seg == 4
    if hair.mean() < .005: return None
    p = X @ K2.T; p = p[:, :2] / p[:, 2:]
    zf = np.full((h, w), np.inf)   # profondeur FLAME, z-buffer
    for tri in f:
        q = p[tri]; x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, [w, h])
        if x1 <= x0 or y1 <= y0: continue
        a, b_, c_ = q[0], q[1] - q[0], q[2] - q[0]; dt = b_[0]*c_[1] - b_[1]*c_[0]
        if abs(dt) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) - a[0], np.arange(y0, y1) - a[1]); u = (gx*c_[1] - gy*c_[0]) / dt; v = (b_[0]*gy - b_[1]*gx) / dt
        zz = X[tri[0], 2]*(1-u-v) + X[tri[1], 2]*u + X[tri[2], 2]*v; m = (u >= 0) & (v >= 0) & (u + v <= 1); s = zf[y0:y1, x0:x1]; s[m] = np.minimum(s[m], zz[m])
    ok = np.isfinite(z) & (z > 0) & (al > .5); fit = ok & np.isfinite(zf) & ndi.binary_erosion(seg == 3, iterations=3)
    zs, zm = z[fit], zf[fit]; keep = np.ones(len(zs), bool)
    for _ in range(6):
        A_ = np.stack([zs[keep], np.ones(keep.sum())], 1); a1, b1 = np.linalg.lstsq(A_, zm[keep], rcond=None)[0]; r = zm - (a1*zs + b1); keep = np.abs(r) < 3 * (1.4826*np.median(np.abs(r[keep])) + 1e-9)
    zc = a1 * z + b1; good = ok & hair
    idx = ndi.distance_transform_edt(~good, return_distances=False, return_indices=True); zc = zc[idx[0], idx[1]]
    zc = cv2.GaussianBlur(cv2.medianBlur(zc.astype(np.float32), 5), (0, 0), 1.5)
    soft = cv2.GaussianBlur(hair.astype(np.float32), (0, 0), 1.2) * np.clip(al * 1.3, 0, 1)
    ys, xs = np.arange(0, h, pas), np.arange(0, w, pas); gx, gy = np.meshgrid(xs, ys); n0, n1 = gx.shape
    Z = zc[gy, gx].astype(np.float64); P = (np.stack([gx, gy, np.ones_like(gx)], -1) @ np.linalg.inv(K2).T) * Z[..., None]
    inm = ndi.binary_dilation(hair, iterations=pas)[gy, gx]; i = np.arange(n0*n1).reshape(n0, n1)
    t = np.concatenate([np.stack([i[:-1, :-1], i[1:, :-1], i[:-1, 1:]], -1).reshape(-1, 3), np.stack([i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 3)])
    zt = Z.ravel()[t]; t = t[inm.ravel()[t].any(1) & (np.ptp(zt, 1) < .035)]
    lin = (D['rgb'].astype(np.float32) / 255) ** 2.2
    med = np.median(lin[hair & (al > .9)], 0)
    # cuir chevelu : teinte la ou la photo montre des cheveux, et partout ou elle ne voit pas
    q = np.round(p).astype(int); inside = (q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h)
    qq = np.clip(q, 0, [w-1, h-1]); vis = inside & (X[:, 2] < zf[qq[:, 1], qq[:, 0]] + .006)
    wv = np.zeros(len(X)); sc = np.asarray(scalp_ids).astype(int)
    wv[sc] = np.where(vis[sc], cv2.GaussianBlur(hair.astype(np.float32), (0, 0), 3)[qq[sc, 1], qq[sc, 0]], 1.)
    return dict(P=P.reshape(-1, 3), t=t, pix=np.stack([gx, gy], -1).reshape(-1, 2).astype(np.float64), lin=lin, soft=soft, med=med, scalp=wv)
def rasteriser(H, V, P2, zb, N):
    zh = np.full((N, N), -1e9); px = np.zeros((N, N, 2)); nr = np.zeros((N, N, 3))
    tv = V[H['t']]; fn = unit(np.cross(tv[:, 1] - tv[:, 0], tv[:, 2] - tv[:, 0])); fn[fn[:, 2] < 0] *= -1
    vn = np.zeros_like(V)
    for c in range(3): np.add.at(vn, H['t'][:, c], fn)
    vn = unit(vn)
    for tri in H['t']:
        q = P2[tri]; x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, N)
        if x1 <= x0 or y1 <= y0: continue
        a, b_, c_ = q[0], q[1] - q[0], q[2] - q[0]; dt = b_[0]*c_[1] - b_[1]*c_[0]
        if abs(dt) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - a[0], np.arange(y0, y1) + .5 - a[1]); u = (gx*c_[1] - gy*c_[0]) / dt; v = (b_[0]*gy - b_[1]*gx) / dt
        b3 = np.stack([1-u-v, u, v], -1); zz = b3 @ V[tri, 2]; m = (b3 >= -1e-6).all(-1) & (zz > zh[y0:y1, x0:x1])
        zh[y0:y1, x0:x1][m] = zz[m]; px[y0:y1, x0:x1][m] = (b3 @ H['pix'][tri])[m]; nr[y0:y1, x0:x1][m] = (b3 @ vn[tri])[m]
    show = (zh > -1e8) & (zh > zb - .006); xy = [px[show][:, 1], px[show][:, 0]]
    a_ = ndi.map_coordinates(H['soft'], xy, order=1, mode='nearest'); c_ = np.stack([ndi.map_coordinates(H['lin'][..., j], xy, order=1, mode='nearest') for j in range(3)], 1)
    return dict(m=show, a=np.clip(a_, 0, 1)[:, None], c=c_, n=unit(nr[show]))

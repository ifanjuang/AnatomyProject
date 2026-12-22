"""Outils FLAME communs (worker) : masques, faces, reperes MediaPipe sur le maillage, projection, pose rigide."""
import io, json, zipfile, pickle, numpy as np, cv2
from pathlib import Path
from chemins import CH

class _Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
_z = zipfile.ZipFile(Path(CH['FLAME_ZIPS']) / 'FLAME_masks.zip')
MK = _Safe(io.BytesIO(_z.read([n for n in _z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
idx = lambda k: np.asarray(MK[k]).astype(int)
F = np.load(CH['FLAME_ASSETS'])['faces'].astype(int)
FV = np.zeros(5023, bool); FV[idx('face')] = True
for _k in ('left_eyeball', 'right_eyeball', 'lips'): FV[idx(_k)] = False
_e = np.load(io.BytesIO(zipfile.ZipFile(Path(CH['FLAME_ZIPS']) / 'mediapipe_landmark_embedding.zip').read('mediapipe_landmark_embedding.npz')))
EFI, EBC, ELI = _e['lmk_face_idx'].astype(int), _e['lmk_b_coords'], _e['landmark_indices'].astype(int)
ROW = {int(i): j for j, i in enumerate(ELI)}
OVAL = {10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109}
ARETES = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)

def proj(X, K):
    p = X @ K.T; return p[:, :2] / p[:, 2:]

def reperes(X, ids):
    """points 3D du maillage aux reperes MediaPipe ids (plongement FLAME officiel)"""
    r = [ROW[i] for i in ids]; return np.einsum('nk,nkd->nd', EBC[r], X[F[EFI[r]]])

def mp(dossier, cle=None):
    q = json.load(open(Path(dossier) / 'mp.json')); q = q[cle] if cle else next(iter(q.values())); return np.array(q['L'], np.float64)

def raster(P, z_, H, W):
    zb = np.full((H, W), 1e9); fid = np.full((H, W), -1); bar = np.zeros((H, W, 3))
    for i, tri in enumerate(F):
        p = P[tri]; x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, [W, H])
        a, b, c = p[0], p[1] - p[0], p[2] - p[0]; dt = b[0] * c[1] - b[1] * c[0]
        if abs(dt) < 1e-12 or x1 <= x0 or y1 <= y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - a[0], np.arange(y0, y1) + .5 - a[1]); u = (gx * c[1] - gy * c[0]) / dt; v = (b[0] * gy - b[1] * gx) / dt
        w = np.stack([1 - u - v, u, v], -1); zz = w @ z_[tri]; m = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (zz < zb[y0:y1, x0:x1])
        zb[y0:y1, x0:x1][m] = zz[m]; fid[y0:y1, x0:x1][m] = i; bar[y0:y1, x0:x1][m] = w[m]
    return fid, bar

def accroches(X, K, L):
    """reperes MediaPipe de la photo -> (triangle, barycentriques) sur le maillage tel qu'il se projette (hors contour et bouche)"""
    P = proj(X, K); lo = P.min(0); s = 700 / np.ptp(P, 0).max(); hw = np.ceil(np.ptp(P, 0) * s).astype(int) + 2
    fid, bar = raster((P - lo) * s, X[:, 2], hw[1], hw[0]); out = {}
    for i in range(468):
        if i in OVAL or L[i, 1] > L[2, 1]: continue
        x, y = ((L[i] - lo) * s).astype(int)
        if 0 <= x < hw[0] and 0 <= y < hw[1] and fid[y, x] >= 0: out[i] = (fid[y, x], bar[y, x])
    return out

def pose(X, acc, L, K):
    """pose rigide de X qui amene ses points d'accroche sur les reperes L ; renvoie X pose et l'ecart en pixels"""
    ids = sorted(acc); P3 = np.array([acc[i][1] @ X[F[acc[i][0]]] for i in ids]); c = P3.mean(0); Q = np.ascontiguousarray(P3 - c); p2 = np.ascontiguousarray(L[ids])
    ok, r, t = cv2.solvePnP(Q, p2, K, None, flags=cv2.SOLVEPNP_SQPNP); r, t = cv2.solvePnPRefineLM(Q, p2, K, None, r, t)
    e = np.linalg.norm(cv2.projectPoints(Q, r, t, K, None)[0][:, 0] - p2, axis=1)
    return (X - c) @ cv2.Rodrigues(r)[0].T + t[:, 0], e

def similitude(A, B, sel=FV):
    """echelle * rotation qui amene A sur B (centres sur sel) : renvoie (s*R, centre A, centre B)"""
    a, b = A[sel] - A[sel].mean(0), B[sel] - B[sel].mean(0); U, D, Vt = np.linalg.svd(a.T @ b); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    return ((D * np.diag(E)).sum() / (a ** 2).sum()) * (U @ E @ Vt), A[sel].mean(0), B[sel].mean(0)

def caler_sur(V, X):
    """place V (autre maillage FLAME) sur X par similitude, puis pose fine sur la photo"""
    M, ca, cb = similitude(V, X); return (V - ca) @ M + cb

def poser_photo(V, X, K, L):
    """V calee sur X, puis deux passes de pose sur les reperes de la photo (accroches propres au maillage)"""
    M = caler_sur(V, X); Mp = pose(M, accroches(X, K, L), L, K)[0]; return pose(Mp, accroches(Mp, K, L), L, K)

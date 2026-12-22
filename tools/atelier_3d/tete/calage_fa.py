"""Deforme le visage FLAME sur la surface Face Anything, le long des rayons camera (la projection sur la photo ne change pas).
usage (worker) : calage_fa.py <dossier_vue> <profondeur_fa.npz> <force 0..1> <sortie_cam.npz> [echelle geo|ajustee] [lissage] [sortie_masque.npz]"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, os, zipfile, pickle, numpy as np
from scipy import ndimage as ndi, sparse
from scipy.sparse.linalg import spsolve
d, fa, force, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
mode = sys.argv[5] if len(sys.argv) > 5 else 'geo'; lam = float(sys.argv[6]) if len(sys.argv) > 6 else 1.5
C = dict(np.load(os.path.join(d, 'cam.npz'))); X = C['Xc'].astype(np.float64); uv = C['uv'][:, :2]; K = C['K'].astype(np.float64)
Q = np.load(fa); D = Q['depth'].astype(np.float64); Kf = Q['K'].astype(np.float64); o, s = Q['origine'], float(Q['echelle'])
f = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'))['faces'].astype(int)
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z_ = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); MK = Safe(io.BytesIO(z_.read([n for n in z_.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
idx = lambda k: np.asarray(MK[k]).astype(int)
t = X[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); VN = np.zeros_like(X)
for k in range(3): np.add.at(VN, f[:, k], fn)
VN /= np.maximum(np.linalg.norm(VN, axis=1, keepdims=True), 1e-12)
facing = -(VN * X / np.linalg.norm(X, axis=1, keepdims=True)).sum(1)
if np.median(facing[idx('nose')]) < 0: facing = -facing
S = np.load(os.path.join(d, 'sapiens_raw_0.npz')); h, w = S['seg'].shape
skin = ndi.binary_erosion(np.isin(S['seg'], [3, 24, 25]) & (S['alpha'] > .6), iterations=4)
q = np.round(uv - S['crop_xy']).astype(int); ins = (q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h); qq = np.clip(q, 0, [w - 1, h - 1])
p = (uv - o) * s; inf_ = (p >= 0).all(1) & (p[:, 0] < D.shape[1] - 1) & (p[:, 1] < D.shape[0] - 1)
zf = ndi.map_coordinates(D, [p[:, 1], p[:, 0]], order=1, mode='nearest')
isface = np.zeros(len(X), bool); isface[idx('face')] = True
for k in ('left_eyeball', 'right_eyeball'): isface[idx(k)] = False
ok = ins & inf_ & isface & skin[qq[:, 1], qq[:, 0]] & (facing > .35) & np.isfinite(zf) & (zf > 0)
if ok.sum() < 150: sys.exit(f'calage Face Anything impossible : {int(ok.sum())} points de peau seulement')
keep = ok.copy()
if mode == 'ajustee':
    for _ in range(6):
        A = np.stack([zf[keep], np.ones(keep.sum())], 1); a1, b1 = np.linalg.lstsq(A, X[keep, 2], rcond=None)[0]; r = X[:, 2] - (a1 * zf + b1); keep = ok & (np.abs(r) < 3 * (1.4826 * np.median(np.abs(r[keep])) + 1e-9))
else:
    a1 = (np.median(X[ok, 2]) / K[0, 0]) / (np.median(zf[ok]) / (Kf[0, 0] / s))     # metres par pixel de photo, cote FLAME / cote Face Anything
    for _ in range(6):
        r = X[:, 2] - a1 * zf; b1 = np.median(r[keep]); r -= b1; keep = ok & (np.abs(r) < 3 * (1.4826 * np.median(np.abs(r[keep])) + 1e-9))
res = np.where(ok, a1 * zf + b1 - X[:, 2], 0); wt = (ok & (np.abs(res) < .03)).astype(float)
e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0); n = len(X)
W_ = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)); W_ = W_ + W_.T; L = sparse.diags(np.asarray(W_.sum(1)).ravel()) - W_
M_ = (sparse.diags(wt + 2e-3) + lam * L).tocsr(); b_ = wt * res; dz = spsolve(M_.tocsc(), b_)
# chaque oeil (globe + paupieres) bouge d'un bloc ; le reste du visage est resolu autour
fixe = np.zeros(n, bool)
for cote in ('left', 'right'):
    ball = idx(f'{cote}_eyeball'); reg = idx(f'{cote}_eye_region') if f'{cote}_eye_region' in MK else ball
    c_ = X[ball].mean(0); ray = np.linalg.norm(X[ball] - c_, axis=1).max()
    bloc = np.union1d(ball, reg[np.linalg.norm(X[reg] - c_, axis=1) < 1.5 * ray]); autour = np.setdiff1d(bloc, ball)
    dz[bloc] = np.median(dz[autour if len(autour) else ball]); fixe[bloc] = True
lib = ~fixe; dz[lib] = spsolve(M_[lib][:, lib].tocsc(), b_[lib] - M_[lib][:, fixe] @ dz[fixe])
dz = np.clip(dz, -.025, .025) * force
C['Xc'] = X * ((X[:, 2] + dz) / X[:, 2])[:, None]
if 'vertices' in C: del C['vertices']
np.savez(out, **C)
if len(sys.argv) > 7: np.savez(sys.argv[7], mesure=wt > 0)          # points mesures sur la surface (les autres sont lisses)
m = wt > 0; print('calage face anything : ecart median a la surface %.1f mm -> %.1f mm, deplacement max %.1f mm, %d points' % (1000 * np.median(np.abs(res[m])), 1000 * np.median(np.abs(res[m] - dz[m])), 1000 * np.abs(dz).max(), m.sum()))

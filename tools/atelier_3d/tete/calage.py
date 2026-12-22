"""Cale le volume du maillage FLAME sur la profondeur Sapiens2, le long des rayons camera (la projection ne change pas).
usage (worker) : calage.py <dossier_vue> <force 0..1> <sortie_cam.npz>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, os, zipfile, pickle, numpy as np
from scipy import ndimage as ndi, sparse
from scipy.sparse.linalg import spsolve
d, force, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
C = dict(np.load(os.path.join(d, 'cam.npz'))); X = C['Xc'].astype(np.float64); uv = C['uv'][:, :2]
S = np.load(os.path.join(d, 'sapiens_raw_0.npz')); Z = S['points'][..., 2]; h, w = Z.shape
f = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'))['faces'].astype(int)
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z_ = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); MK = Safe(io.BytesIO(z_.read([n for n in z_.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
t = X[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); VN = np.zeros_like(X)
for k in range(3): np.add.at(VN, f[:, k], fn)
VN /= np.maximum(np.linalg.norm(VN, axis=1, keepdims=True), 1e-12)
face = np.asarray(MK['face']).astype(int); facing = -(VN * X / np.linalg.norm(X, axis=1, keepdims=True)).sum(1)
if np.median(facing[np.asarray(MK['nose']).astype(int)]) < 0: facing = -facing
skin = ndi.binary_erosion(np.isin(S['seg'], [3, 24, 25]) & (S['alpha'] > .6), iterations=4)
q = np.round(uv - S['crop_xy']).astype(int); ins = (q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h); qq = np.clip(q, 0, [w - 1, h - 1])
zs = Z[qq[:, 1], qq[:, 0]]; isface = np.zeros(len(X), bool); isface[face] = True
for k in ('left_eyeball', 'right_eyeball'): isface[np.asarray(MK[k]).astype(int)] = False
ok = ins & isface & skin[qq[:, 1], qq[:, 0]] & (facing > .35) & np.isfinite(zs) & (zs > 0)
keep = ok.copy()
for _ in range(6):
    A = np.stack([zs[keep], np.ones(keep.sum())], 1); a1, b1 = np.linalg.lstsq(A, X[keep, 2], rcond=None)[0]; r = X[:, 2] - (a1 * zs + b1); keep = ok & (np.abs(r) < 3 * (1.4826 * np.median(np.abs(r[keep])) + 1e-9))
res = np.where(ok, a1 * zs + b1 - X[:, 2], 0); wt = (ok & (np.abs(res) < .02)).astype(float)
e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0); n = len(X)
W_ = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)); W_ = W_ + W_.T; L = sparse.diags(np.asarray(W_.sum(1)).ravel()) - W_
dz = spsolve((sparse.diags(wt + 2e-3) + 1.5 * L).tocsc(), wt * res); dz = np.clip(dz, -.015, .015) * force
for k in ('left_eyeball', 'right_eyeball'):
    i = np.asarray(MK[k]).astype(int); dz[i] = np.median(dz[i])
C['Xc'] = X * ((X[:, 2] + dz) / X[:, 2])[:, None]
if 'vertices' in C: del C['vertices']
np.savez(out, **C)
m = wt > 0; print('calage sapiens : ecart median au nuage %.1f mm -> %.1f mm, deplacement max %.1f mm, %d points' % (1000 * np.median(np.abs(res[m])), 1000 * np.median(np.abs(res[m] - dz[m])), 1000 * np.abs(dz).max(), m.sum()))

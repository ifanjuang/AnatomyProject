"""Apercu tete + corps + habits. worker. usage : corps_rendu.py <dossier corps> <cam tete .npz> <albedo tete> <image.jpg> [angles 0,45,180] [couches corps,bas,haut,chaussures] [zoom cou]"""
import sys, numpy as np, cv2
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from scipy import ndimage as ndi
sys.path.insert(0, str(Path(__file__).parent)); from cils import unit
from studio_serveur import repere
import chemins
import json; O = Path(sys.argv[1]); INC = np.radians(json.loads((O / 'corps.json').read_text())['inclinaison']); X = np.load(sys.argv[2])['Xc'].astype(float); o, R = repere(X); D = np.load(chemins.CH['FLAME_ASSETS']); ang = [float(a) for a in (sys.argv[5] if len(sys.argv) > 5 else '0,45,180').split(',')]; co = (sys.argv[6] if len(sys.argv) > 6 else 'corps,chaussures,bas,haut').split(','); Z = len(sys.argv) > 7
im = lambda p: cv2.imread(str(p), -1).astype(np.float32) / 255; L = [('tete', np.load(O / 'tete_col.npz')['V'] if (O / 'tete_col.npz').exists() else (X - o) @ R, D['faces'].astype(int), np.stack([D['uvs'][D['uv_faces']][..., 0], 1 - D['uvs'][D['uv_faces']][..., 1]], -1), im(sys.argv[3])[..., :3])]
for c in co:
    if (O / f'{c}.npz').exists(): z = np.load(O / f'{c}.npz'); L.append((c, z['V'], z['f'], z['uv'], im(O / f'{c}_couleur.png')))
ci, si = np.cos(INC), np.sin(INC); RD = np.array([[1, 0, 0], [0, ci, -si], [0, si, ci]]).T; L = [(a, V @ RD.T, *q) for a, V, *q in L]
_y = np.concatenate([V[:, 1] for _, V, *_ in L]); HAUT, CENTRE = float(np.ptp(_y)), float((_y.max() + _y.min()) / 2)      # tout le corps dans l'image
def vue(a):
    a = np.radians(a); Ry = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]]); H, Wd = (1300, 720) if not Z else (900, 900); s, cy = (min(720., 1240 / HAUT), CENTRE) if not Z else (2000., -.14); zb = np.full((H, Wd), -9.); C = np.full((H, Wd, 3), .16)
    for nom, V, f, uv, T in L:
        P = V @ Ry; t = V[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V); [np.add.at(N, f[:, k], fn) for k in range(3)]; N = unit(N); N *= np.sign((N * (V - V.mean(0))).sum(1).mean()); N = N @ Ry; q = np.stack([P[:, 0] * s + Wd / 2, H / 2 - (P[:, 1] - cy) * s], 1); S = T.shape[0]; nx = N[f]
        for k in range(len(f)):
            p = q[f[k]]; x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, [Wd, H])
            if x1 <= x0 or y1 <= y0: continue
            e1, e2 = p[1] - p[0], p[2] - p[0]; dt = e1[0] * e2[1] - e1[1] * e2[0]
            if abs(dt) < 1e-9: continue
            gx, gy = np.arange(x0, x1) + .5 - p[0, 0], (np.arange(y0, y1) + .5 - p[0, 1])[:, None]; u, v = (gx * e2[1] - gy * e2[0]) / dt, (e1[0] * gy - e1[1] * gx) / dt; b = np.stack([1 - u - v, u, v], -1); zz = b @ P[f[k], 2]; m = (b >= -1e-5).all(-1) & (zz > zb[y0:y1, x0:x1])
            if not m.any(): continue
            w = b[m] @ uv[k]; tx = T[(w[:, 1] * S).astype(int).clip(0, S - 1), (w[:, 0] * S).astype(int).clip(0, S - 1)]; g = tx[:, 3] > .5 if tx.shape[1] == 4 else np.ones(len(tx), bool); ii = np.argwhere(m)[g] + [y0, x0]; n = unit(b[m] @ nx[k])[g]; li = .35 + .75 * np.clip(n @ unit(np.array([.35, .5, .8])), 0, 1); C[ii[:, 0], ii[:, 1]] = (tx[g, :3] ** 2.2 * li[:, None] * 1.1) ** (1 / 2.2); zb[ii[:, 0], ii[:, 1]] = zz[m][g]
    return (C.clip(0, 1) * 255).astype(np.uint8)
cv2.imwrite(sys.argv[4], np.concatenate([vue(a) for a in ang], 1), [1, 90])

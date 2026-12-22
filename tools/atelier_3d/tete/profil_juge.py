"""Juge de profil : contour reel du visage (Sapiens, peau contre fond) contre la silhouette de chaque tete, en mm. worker.
usage : profil_juge.py <dossier profils> <sortie.json> nom=cam.npz [...] [--image planche.jpg]
Pas de reperes : pose libre (3 rotations, echelle, translation, projection faiblement perspective) cherchee depuis plusieurs departs,
puis chaque tete essaie aussi les poses trouvees pour les autres (aucune n'est desavantagee par un mauvais depart).
Ecart = moyenne de (contour tete -> bord photo) et (bord photo dans la hauteur du visage -> contour tete), plafonne, en mm de la tete."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, cv2
from pathlib import Path
from scipy import ndimage as ndi
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).parent))
from flame_outils import F, idx
PEAU, FOND = (3, 24, 25), (0,)
_o = np.ones(5023, bool)
for _k in ('left_eyeball', 'right_eyeball'): _o[idx(_k)] = False
TOUT = F[_o[F].all(1)]
_v = np.zeros(5023, bool)
for _k in ('face', 'nose', 'lips', 'forehead', 'eye_region'): _v[idx(_k)] = True
SENS_YAW = -1.   # signe du lacet qui tourne le visage vers la droite de l'image (verifie sur image)
LEVRES = idx('lips'); POIDS_LEVRES = .5   # ancrage : les levres (Sapiens 24/25) se voient de profil, pas les yeux
VIS = F[_v[F].all(1)]; FACE = np.unique(VIS); CAP_MM = 8.
POIDS_UV = 1.   # ancrage dense : carte UV de Pixel3DMM (p3d_uv_profils.py), sert a poser, jamais a noter
UV_FLAME = np.load((RAC + '/Face3D/pixel3dmm/assets/flame_uv_coords.npy')).astype(np.float64); UV_FLAME[:, 1] = 1 - UV_FLAME[:, 1]
UV_VAL = np.load((RAC + '/Face3D/pixel3dmm/assets/uv_valid_verty_noEyes.npy'))
ZPROF = ('front', 'arete du nez', 'pointe du nez', 'levre haut', 'levre bas', 'menton')

def zones(X):
    """zone de profil de chaque sommet du visage (au repos, y vers le bas) : -1 hors zones"""
    z = -np.ones(5023, int); y = X[:, 1]; n, l = idx('nose'), idx('lips'); f = idx('forehead')
    z[f] = 0; ym = np.median(y[n]); z[n[y[n] <= ym]] = 1; z[n[y[n] > ym]] = 2
    yl = np.median(y[l]); z[l[y[l] <= yl]] = 3; z[l[y[l] > yl]] = 4
    fa = idx('face'); z[fa[(y[fa] > y[l].max()) & (z[fa] < 0)]] = 5
    return z

def bord(seg, k):
    """points du bord peau/fond de la photo, sur la grille reduite de facteur k"""
    pe = np.isin(seg, PEAU); fo = np.isin(seg, FOND)
    b = pe & ~ndi.binary_erosion(pe) & ndi.binary_dilation(fo, iterations=2); b[[0, -1], :] = b[:, [0, -1]] = False
    pe_k = cv2.resize(pe.astype(np.uint8), None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST) > 0
    ys, xs = np.nonzero(b); return np.stack([xs, ys], 1) * k, pe_k

def proj(X, p):
    R = Rotation.from_rotvec(p[:3]).as_matrix(); Y = (X - X[FACE].mean(0)) @ R.T; return p[3] * Y[:, :2] + p[4:6]

def contour_tete(P, hw):
    """pixels de la silhouette de la tete qui appartiennent au visage (ni cou, ni crane, ni oreilles)"""
    a = np.zeros(hw, np.uint8); cv2.fillPoly(a, list(np.round(P[TOUT] * 4).astype(np.int32)), 1, shift=2)
    f = np.zeros(hw, np.uint8); cv2.fillPoly(f, list(np.round(P[VIS] * 4).astype(np.int32)), 1, shift=2)
    a = ndi.binary_fill_holes(cv2.morphologyEx(a, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0)    # petits trous entre triangles arrondis
    f = cv2.dilate(f, np.ones((3, 3), np.uint8)) > 0
    b = a & ~ndi.binary_erosion(a); return b & f

class Vue:
    def __init__(s, q, taille=320, uvf=None):
        seg = q['seg']; s.k = taille / max(seg.shape); s.hw = (int(np.ceil(seg.shape[0] * s.k)) + 1, int(np.ceil(seg.shape[1] * s.k)) + 1)
        s.B, s.peau = bord(seg, s.k); m = np.zeros(s.hw, bool); bi = np.round(s.B).astype(int); m[np.clip(bi[:, 1], 0, s.hw[0] - 1), np.clip(bi[:, 0], 0, s.hw[1] - 1)] = True
        lv = np.isin(seg, (24, 25)); s.levres = np.array(np.nonzero(lv)[::-1]).mean(1) * s.k if lv.sum() > 30 else None
        s.uv = None
        if uvf is not None and Path(uvf).exists():
            u = np.load(uvf); M = u['masque']; yy, xx = np.nonzero(M); Hu, Wu = M.shape; y0, y1, x0, x1 = u['boite'][:4]; e = float(u['echelle_rgb'])
            pix = np.stack([x0 + (xx + .5) * (x1 - x0) / Wu, y0 + (yy + .5) * (y1 - y0) / Hu], 1) * e * s.k
            from scipy.spatial import cKDTree
            d, i = cKDTree(u['uv'][yy, xx]).query(UV_FLAME[UV_VAL]); ok = d < .006
            if ok.sum() > 50: s.uv = (UV_VAL[ok], pix[i[ok]])
        s.dB = ndi.distance_transform_edt(~m); ys, xs = np.nonzero(s.peau); s.c = np.array([xs.mean(), ys.min() + .35 * np.ptp(ys)]); s.h = np.ptp(ys)
    def cout(s, X, p, detail=False, cap_mm=CAP_MM):
        P = proj(X, p); C = contour_tete(P, s.hw)
        if C.sum() < 20: return 1e3
        cap = cap_mm / 1000 * p[3]; ys, xs = np.nonzero(C); a = np.minimum(s.dB[ys, xs], cap).mean()
        dM = ndi.distance_transform_edt(~C); bi = np.round(s.B).astype(int); ok = (bi[:, 1] >= ys.min()) & (bi[:, 1] <= ys.max()) & (bi[:, 0] >= 0) & (bi[:, 0] < s.hw[1]) & (bi[:, 1] < s.hw[0])
        b = np.minimum(dM[bi[ok, 1], bi[ok, 0]], cap).mean() if ok.sum() > 10 else cap
        mm = 1000 * (a + b) / 2 / p[3]
        if s.uv is not None: mm = mm + POIDS_UV * min(1000 * np.median(np.linalg.norm(P[s.uv[0]] - s.uv[1], axis=1)) / p[3], 30.)
        if s.levres is not None: mm = mm + POIDS_LEVRES * min(1000 * np.linalg.norm(P[LEVRES].mean(0) - s.levres) / p[3], 30.)
        return (mm, C) if detail else mm

    def mesure(s, X, p, Z):
        """note (sans les ancrages) : ecart du contour, total et par zone de profil, en mm"""
        P = proj(X, p); C = contour_tete(P, s.hw); cap = CAP_MM / 1000 * p[3]
        if C.sum() < 20: return {k: np.nan for k in ('contour',) + ZPROF}
        ys, xs = np.nonzero(C); da = np.minimum(s.dB[ys, xs], cap)
        dM = ndi.distance_transform_edt(~C); bi = np.round(s.B).astype(int); ok = (bi[:, 1] >= ys.min()) & (bi[:, 1] <= ys.max()) & (bi[:, 0] >= 0) & (bi[:, 0] < s.hw[1]) & (bi[:, 1] < s.hw[0])
        b = np.minimum(dM[bi[ok, 1], bi[ok, 0]], cap).mean() if ok.sum() > 10 else cap
        from scipy.spatial import cKDTree
        v = FACE[Z[FACE] >= 0]; _, j = cKDTree(P[v]).query(np.stack([xs, ys], 1)); zc = Z[v[j]]
        out = {'contour': float(1000 * (da.mean() + b) / 2 / p[3])}
        for i, n in enumerate(ZPROF): out[n] = float(1000 * da[zc == i].mean() / p[3]) if (zc == i).sum() >= 5 else np.nan
        return out

def ajuste(v, X, departs, n=(300, 300)):
    best = None
    for x0 in departs:
        x0 = minimize(lambda p: v.cout(X, p, cap_mm=40), x0, method='Nelder-Mead', options=dict(maxfev=n[0], initial_simplex=np.vstack([x0, x0 + np.diag([.15, .15, .1, x0[3] * .08, 10, 10])]))).x
        r = minimize(lambda p: v.cout(X, p), x0, method='Nelder-Mead', options=dict(maxfev=n[0], initial_simplex=np.vstack([x0, x0 + np.diag([.12, .12, .08, x0[3] * .05, 6, 6])]), xatol=1e-3, fatol=1e-3))
        if best is None or r.fun < best.fun: best = r
    r = minimize(lambda p: v.cout(X, p), best.x, method='Nelder-Mead', options=dict(maxfev=n[1], initial_simplex=np.vstack([best.x, best.x + np.diag([.04, .04, .03, best.x[3] * .02, 2, 2])])))
    return r if r.fun < best.fun else best

def departs(v, X):
    h = np.ptp(X[FACE][:, 1]); s0 = .8 * v.h / h; out = []
    ys, xs = np.nonzero(v.peau); sens = np.sign(v.B[:, 0].mean() - xs.mean()) or 1.   # le bord peau/fond est du cote ou regarde le visage
    yaws = [-90, -60, 60, 90]; yaws = [y for y in yaws if np.sign(y) == sens * SENS_YAW] or yaws
    for yaw in np.radians(yaws):
        for pitch in [0.]:
            rv = Rotation.from_euler('yx', [yaw, pitch]).as_rotvec(); p = np.r_[rv, s0, v.c]; C = contour_tete(proj(X, p), v.hw)
            if C.any(): ys, xs = np.nonzero(C); p[4:6] += v.B.mean(0) - np.r_[xs.mean(), ys.mean()]
            out.append(p)
    return out

def juger(D, tetes, log=print):
    res = {}
    for f in sorted(Path(D).glob('*/profil.npz')):
        q = np.load(f); v = Vue(q, uvf=f.parent / 'uv.npz'); r = {n: ajuste(v, X, departs(v, X)) for n, X in tetes.items()}
        for n, X in tetes.items():                                   # chaque tete essaie les poses des autres
            for m in tetes:
                if m != n and r[m].fun < 50:
                    rr = ajuste(v, X, [r[m].x], n=(150, 150))
                    if rr.fun < r[n].fun: r[n] = rr
        me = {n: v.mesure(X, r[n].x, zones(X)) for n, X in tetes.items()}
        res[f.parent.name] = {'personne': str(q['personne']), 'ancre_uv': v.uv is not None, 'objectif': {n: float(x.fun) for n, x in r.items()}, 'mm': me, 'pose': {n: x.x.tolist() for n, x in r.items()}}
        log(f.parent.name, 'uv' if v.uv is not None else 'sans uv', ' '.join(f"{n} {me[n]['contour']:.2f}" for n in tetes))
    return res

def planche(D, tetes, res, sortie, cols=4):
    t = []
    for k, e in res.items():
        q = np.load(Path(D) / k / 'profil.npz'); v = Vue(q, 320); im = cv2.resize(q['rgb'][:, :, ::-1], (v.hw[1], v.hw[0]))
        bi = np.round(v.B).astype(int); im[np.clip(bi[:, 1], 0, v.hw[0] - 1), np.clip(bi[:, 0], 0, v.hw[1] - 1)] = (0, 0, 255)
        for (n, X), col in zip(tetes.items(), [(0, 220, 255), (255, 140, 0), (0, 200, 0), (255, 0, 255)]):
            _, C = v.cout(X, np.array(e['pose'][n]), True); im[C] = col
        lab = f"{k[:22]} " + ' '.join(f'{e["mm"][n]["contour"]:.1f}' for n in tetes)
        cv2.putText(im, lab, (3, 14), 0, .4, (255, 255, 255), 3); cv2.putText(im, lab, (3, 14), 0, .4, (0, 0, 0), 1); t.append(cv2.resize(im, (320, 320)))
    while len(t) % cols: t.append(np.full((320, 320, 3), 255, np.uint8))
    cv2.imwrite(str(sortie), np.vstack([np.hstack(t[i:i + cols]) for i in range(0, len(t), cols)]), [cv2.IMWRITE_JPEG_QUALITY, 88])

if __name__ == '__main__':
    a = sys.argv[1:]; img = None
    if '--image' in a: i = a.index('--image'); img = a[i + 1]; del a[i:i + 2]
    D, sortie = a[0], a[1]; tetes = {x.split('=', 1)[0]: np.load(x.split('=', 1)[1])['Xc'].astype(np.float64) for x in a[2:]}
    res = juger(D, tetes, lambda *x: print(*x, flush=True)); json.dump(res, open(sortie, 'w'), indent=1)
    if img: planche(D, tetes, res, img)

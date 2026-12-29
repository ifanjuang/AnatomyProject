"""Calage de points d'une photo (splats SHARP, points Sapiens2...) sur la tete FLAME de la meme photo, le long des rayons.
La projection sur la photo ne bouge jamais : seule la profondeur de chaque point change.
  1. echelle  : mediane des profondeurs FLAME / points sur le visage (couche avant seulement) ;
  2. relief   : pente robuste k de la profondeur des points contre celle de FLAME ; les points sont divises par k autour du visage ;
  3. conformer (0 a 1) : on rapproche en plus chaque point du visage de la surface FLAME ; l'ecart est propage aux voisins
     hors du visage (cheveux, oreilles) en s'attenuant sur `portee` pixels.
Utilise par sharp_tete.py et sapiens_splats.py."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import numpy as np
from scipy.spatial import cKDTree, ConvexHull, Delaunay
from scipy.interpolate import LinearNDInterpolator


class TeteFlame:
    """tete FLAME posee sur une photo : Xc (repere camera, m), uv (pixels). Silhouette elargie et profondeur par pixel."""
    def __init__(self, Xc, uv, marge=.25):
        self.Xc, self.uv = np.asarray(Xc, np.float64), np.asarray(uv, np.float64)
        c = self.uv.mean(0); self.sil = Delaunay(c + (self.uv[ConvexHull(self.uv).vertices] - c) * (1 + marge))
        cell = np.floor(self.uv / 4.0).astype(np.int64); key = cell[:, 0] * 100000 + cell[:, 1]; zmin = {}
        for i in np.argsort(self.Xc[:, 2]): zmin.setdefault(key[i], self.Xc[i, 2])
        vis = np.array([self.Xc[i, 2] - zmin[key[i]] < .006 for i in range(len(self.uv))])   # sommets vus (6 mm du plus proche)
        self.vus = vis; self.zF = LinearNDInterpolator(self.uv[vis], self.Xc[vis, 2])
        self.visage = Delaunay(self.uv[vis][ConvexHull(self.uv[vis]).vertices])
        self.zc = float(np.median(self.Xc[:, 2]))

    def dedans(self, u): return self.sil.find_simplex(u) >= 0


def ecart_mm(z, zf):
    r = 1000 * (z - zf); r = r - np.median(r); return dict(median=float(np.median(np.abs(r))), p90=float(np.percentile(np.abs(r), 90)))


def focale_points(P, garde):
    """focale (pixels de la carte) avec laquelle une carte de points (h,l,3) a ete faite : pixel = f X/Z + c. None : trop peu de points"""
    y, x = np.nonzero(garde & np.isfinite(P).all(-1) & (P[..., 2] > 0))
    if len(y) < 200: return None
    i = np.linspace(0, len(y) - 1, min(len(y), 40000)).astype(int); y, x = y[i], x[i]; Q = P[y, x].astype(np.float64)
    f = [np.polyfit(Q[:, k] / Q[:, 2], p, 1)[0] for k, p in ((0, x), (1, y))]; return float(np.mean(f)) if min(f) > 0 and max(f) < 1.25 * min(f) else None


def relief(tete, u, z, peau=None):
    """combien de fois le relief des points du visage est celui de la tete ajustee ; l'inclinaison est lue a part, les bords (nez vu de cote, joues) ignores. peau : points a croire. None : illisible"""
    i = np.asarray(masques()['face']).astype(int); q = tete.vus[i] if len(tete.uv) > i.max() else np.zeros(1, bool)      # visage seul : le cou et le crane faussent la mesure
    if q.sum() < 200: return None
    zF = LinearNDInterpolator(tete.uv[i[q]], tete.Xc[i[q], 2]); t = np.ptp(tete.uv[i], axis=0).max(); d = .012 * t; g = zF(u); r = np.hypot(zF(u + [d, 0]) - zF(u - [d, 0]), zF(u + [0, d]) - zF(u - [0, d])); q = np.isfinite(g) & np.isfinite(r) & (True if peau is None else peau)
    if q.sum() < 200: return None
    q &= r <= np.percentile(r[q], 85); M = np.column_stack([g[q] - np.median(g[q]), (u[q] - u[q].mean(0)) / t, np.ones(q.sum())]); Z = z[q]; k = np.ones(len(Z), bool)
    for _ in range(8): p = np.linalg.lstsq(M[k], Z[k], rcond=None)[0]; e = np.abs(Z - M @ p); k = e < 2.5 * np.median(e) + 1e-4
    return float(p[0]) if k.mean() > .5 and .4 < p[0] < 2.5 and e[k].mean() / p[0] < .004 else None


def caler(tete, u, z, conformer=0.0, portee=40.0, voisins=32, focale=None, peau=None):
    """u (n,2) pixels, z (n,) profondeur des points (unite quelconque, > 0). Renvoie dict : echelle, relief, z_brut (echelle seule),
    z (cale), dedans (masque silhouette), stats. focale : focale des points / focale de la photo ; eloigner un visage ne doit pas l'etirer. Lever ValueError si trop peu de points sur le visage."""
    u = np.asarray(u, np.float64); z = np.asarray(z, np.float64)
    ded = (z > 0) & tete.dedans(u)
    idx = np.nonzero(ded & (tete.visage.find_simplex(u) >= 0))[0]
    zf = tete.zF(u[idx]); ok = np.isfinite(zf); idx, zf = idx[ok], zf[ok]
    if len(idx) < 200: raise ValueError(f'trop peu de points sur le visage ({len(idx)})')
    s = float(np.median(zf / z[idx]))
    for _ in range(2):                                   # couche avant : les points derriere la surface ne comptent pas
        d = np.abs(s * z[idx] - zf); fr = d < np.percentile(d, 70); s = float(np.median(zf[fr] / z[idx[fr]]))
    if focale:                                           # profondeur x focale photo / focale points : la distance devient juste, le relief est etire d'autant
        m = float(np.median(z[idx])); z = m + (z - m) * focale; s = float(np.median(zf[fr] / z[idx[fr]]))
    zs = s * z
    a, b, k = float(np.median(zs[idx[fr]])), float(np.median(zf[fr])), 1.0
    for _ in range(6):
        x, y = zf[fr] - b, zs[idx[fr]] - a; k = float((x * y).sum() / max((x * x).sum(), 1e-12))
        r = np.abs(y - k * x); g = r < np.percentile(r, 80); a = float(np.median(y[g] - k * x[g]) + a)
        fr = fr.copy(); fr[np.nonzero(fr)[0][~g]] = False
    if focale: k = relief(tete, u[idx], zs[idx], None if peau is None else peau[idx]) or 1.0; a, b = float(np.median(zs[idx])), float(np.median(zf))
    k = float(np.clip(k, .2, 5)); z2 = b + (zs - a) / k; z3 = z2.copy()
    if conformer > 0:
        res = zf - z2[idx]; bon = np.abs(res) < max(np.percentile(np.abs(res), 85), .004)
        tr = cKDTree(u[idx[bon]]); dist, j = tr.query(u[ded], k=voisins); w = 1 / (dist + 1)
        corr = (res[bon][j] * w).sum(1) / w.sum(1) * np.exp(-np.maximum(dist[:, 0] - 2, 0) / portee)
        z3[ded] = z2[ded] + conformer * corr
    return dict(echelle=s, relief=k, z_brut=zs, z=z3, dedans=ded,
                stats=dict(points_compares=int(fr.sum()), ecart_mm_avant=ecart_mm(zs[idx[fr]], zf[fr]), ecart_mm_apres=ecart_mm(z3[idx[fr]], zf[fr])))


def ecrire_ply(path, P, rgb, opacite, echelles, quats=None):
    """PLY 3DGS standard : P (n,3) m, rgb (n,3) sRGB 0..1, opacite (n,) 0..1, echelles (n,3) m, quats (n,4) wxyz (identite sinon)."""
    from plyfile import PlyData, PlyElement
    n = len(P); q = np.tile([1., 0, 0, 0], (n, 1)) if quats is None else quats
    op = np.clip(opacite, 1e-4, 1 - 1e-4)
    a = np.concatenate([P, (np.clip(rgb, 0, 1) - .5) / 0.28209479177387814, np.log(op / (1 - op))[:, None], np.log(np.maximum(echelles, 1e-7)), q], 1).astype(np.float32)
    names = ['x', 'y', 'z', 'f_dc_0', 'f_dc_1', 'f_dc_2', 'opacity', 'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3']
    el = np.empty(n, dtype=[(m, 'f4') for m in names])
    for i, m in enumerate(names): el[m] = a[:, i]
    PlyData([PlyElement.describe(el, 'vertex')]).write(str(path))


_MK = None
def masques():
    """zones officielles de la tete FLAME : {nom: sommets}"""
    global _MK
    if _MK is None:
        import io, zipfile, pickle
        class Safe(pickle.Unpickler):
            def find_class(self, mod, name):
                if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
                raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
        z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip'))
        _MK = Safe(io.BytesIO(z.read([n for n in z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
    return _MK


def repere(Xc):
    """repere tete (le meme que export_tete.py et la visionneuse) pour une tete FLAME posee Xc (repere camera) :
    renvoie o0, R0 avec point_tete = (point_camera - o0) @ R0 ; origine entre les yeux et la bouche, x droite, y haut, z avant."""
    _MK = masques()
    Xc = np.asarray(Xc, np.float64); u = lambda x: x / np.linalg.norm(x); c = lambda k: Xc[np.asarray(_MK[k]).astype(int)].mean(0)
    le, re_, li = c('left_eyeball'), c('right_eyeball'), c('lips'); ex = u(le - re_); up = (le + re_) / 2 - li; up = u(up - ex * (up @ ex)); ez = np.cross(ex, up)
    if (c('nose') - (le + re_) / 2) @ ez < 0: ex, ez = -ex, -ez
    return ((le + re_) / 2 + li) / 2, np.stack([ex, up, ez], 1)

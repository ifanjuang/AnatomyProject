"""Tete en splats posee sur le corps deja fabrique : le corps devient un nuage, un seul fichier pour la personne entiere. worker, -I.
usage : splats_corps.py <dossier tete> <tete.ply> <sortie.ply> [options json]      options : {"points": 700000, "habits": false, "lumiere": true, "couleur": true}
Les epaules et les habits de la tete en splats sont retires (le corps a les siennes), les cheveux tombants restent. La peau du corps prend la teinte et la lumiere du cou de la photo ; la sous-couche grise reste grise."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import CH
import json, sys
from pathlib import Path
import numpy as np
from splats_fusion import CHEVEUX, PEAU, lit, rendu
CORPS_, CHEV_, HABIT_ = 0, 1, 2


def normales(V, F):
    """vers l'exterieur, quel que soit le sens des faces"""
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); m = V[F].mean(1); n = n if (n * (m - m.mean(0))).sum() > 0 else -n
    N = np.zeros_like(V); [np.add.at(N, F[:, i], n) for i in range(3)]; return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)


def sous_menton(V):
    """hauteur du dessous du menton : la ou le profil recule sous la pointe (repere tete : y haut, z avant)"""
    p = V[np.abs(V[:, 0]) < .012]; b = np.arange(-.05, -.14, -.004); z = np.array([p[np.abs(p[:, 1] - y) < .004][:, 2].max(initial=-1) for y in b]); k = z > -1
    if k.sum() < 4: return -.085
    b, z = b[k], z[k]; i = int(z[:9].argmax()); r = np.nonzero(z[i:] < z[i] - .018)[0]; return float(b[i + r[0]] if len(r) else b[-1])


def seme(V, F, n, g, poids=None):
    """n points sur un maillage, au prorata des surfaces : (points, face, coordonnees, pas moyen par point)"""
    a = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 2; w = a * (1 if poids is None else poids); k = g.choice(len(F), n, p=w / w.sum()); u, v = g.random((2, n)); m = u + v > 1; u[m], v[m] = 1 - u[m], 1 - v[m]; b = np.stack([1 - u - v, u, v], 1)
    return (V[F[k]] * b[..., None]).sum(1), k, b, np.sqrt(a[k] / np.maximum(n * w[k] / w.sum(), 1e-9))


def tourne(N):
    """quaternion (wxyz) dont le 3e axe est N"""
    from scipy.spatial.transform import Rotation
    h = np.where(np.abs(N[:, :1]) < .9, [[1., 0, 0]], [[0, 1., 0]]); x = np.cross(h, N); x /= np.linalg.norm(x, axis=1, keepdims=True); return Rotation.from_matrix(np.stack([x, np.cross(N, x), N], -1)).as_quat()[:, [3, 0, 1, 2]]


def etiquette(P, c, o, seg, K):
    """peau, cheveux ou habit pour chaque point : lu sur la photo pour ceux qu'elle voit, puis vote des plus proches en place et en couleur"""
    from scipy.spatial import cKDTree
    h, l = seg.shape; u = np.round(P[:, :2] / P[:, 2:] * K[0, 0] + K[:2, 2]).astype(int); d = np.all((u >= 0) & (u < [l, h]), 1) & (o > .3); z = np.full((h // 4 + 1, l // 4 + 1), np.inf); i = np.nonzero(d)[0]; np.minimum.at(z, (u[i, 1] // 4, u[i, 0] // 4), P[i, 2]); i = i[P[i, 2] < z[u[i, 1] // 4, u[i, 0] // 4] + .008]
    s = seg[u[i, 1], u[i, 0]]; v = s > 0; i, s = i[v], s[v]; L = np.where(s == CHEVEUX, CHEV_, np.where(np.isin(s, PEAU), CORPS_, HABIT_)); f = lambda k: np.concatenate([c[k], P[k] * 2.5], 1); _, n = cKDTree(f(i)).query(f(np.arange(len(P))), k=9, workers=-1); return np.stack([(L[n] == e).sum(1) for e in range(3)], 1).argmax(1)


def principal(R, tete, sortie, o):
    from calage_rayons import ecrire_ply, repere; from PIL import Image; from scipy.spatial import cKDTree
    o = {'points': 700000, 'habits': False, 'lumiere': True, 'couleur': True, **o}; cf = R / 'corps/corps.npz'
    if not cf.is_file(): raise ValueError('pas encore de corps pour cette personne : fabrique-le à l’étape Corps')
    raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; S = np.load(raw / pr / 'sapiens_raw_0.npz'); C = np.load(raw / pr / 'cam_tete_repos.npz'); K = C['K'].astype(np.float64).copy(); K[:2, 2] -= S['crop_xy']; o0, R0 = repere(C['Xc'])
    g = np.random.default_rng(0); T_ = lit(tete); X = (T_['P'] - o0) @ R0; e = etiquette(T_['P'], T_['c'], T_['o'], S['seg'], K); FF = np.load(CH['FLAME_ASSETS'])['faces'].astype(np.int64); Vt = np.load(R / 'corps/tete_col.npz')['V']; Nt = normales(Vt, FF)
    z = np.load(cf); V, F, uv = z['V'], z['f'], z['uv']; im = np.asarray(Image.open(R / 'corps/corps_couleur.png').convert('RGB'), np.float32) / 255; haut = sous_menton(Vt)
    pente = lambda Y: haut - .012 - .35 * np.minimum(Y[:, 2] - Vt[np.abs(Vt[:, 1] - haut) < .01][:, 2].mean(), 0)      # coupe plus haute sur la nuque que sous le menton
    # corps, plus dense pres du cou
    cy = V[F].mean(1)[:, 1]; P, k, b, pas = seme(V, F, int(o['points']), g, np.where(cy > haut - .12, 4., 1.)); n = normales(V, F); n = (n[F[k]] * b[..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True); t = (uv[k] * b[..., None]).sum(1); h, l = im.shape[:2]; c = im[np.clip((t[:, 1] * h).astype(int), 0, h - 1), np.clip((t[:, 0] * l).astype(int), 0, l - 1)].astype(np.float64)
    # cou de la tete, un peu rentre : il bouche ce que le col ou la coupe laisse vide
    q = Vt[FF].mean(1)[:, 1]; Q, kq, bq, pq = seme(Vt - .004 * Nt, FF[(q < haut + .03) & (q > haut - .05)], 60000, g); nq = (Nt[FF[(q < haut + .03) & (q > haut - .05)][kq]] * bq[..., None]).sum(1)
    # teinte et lumiere : lues sur l'image que forme la tete, pas point par point (les couches cachees sont plus sombres)
    H, La = S['seg'].shape; u = max(1, round(max(H, La) / 900)); h2, l2 = H // u, La // u; Ku = K.copy(); Ku[:2] /= u; im2, z2, a2 = rendu(Ku, l2, h2)(T_); seg = S['seg'][::u, ::u][:h2, :l2]; yy, xx = np.nonzero(np.isin(seg, PEAU[:2]) & (a2 > .95)); zz = z2[yy, xx]
    Xi = (np.stack([(xx - Ku[0, 2]) / Ku[0, 0] * zz, (yy - Ku[1, 2]) / Ku[1, 1] * zz, zz], 1) - o0) @ R0; ci = np.clip(im2[yy, xx], 0, 1).astype(np.float64)
    peau = np.ptp(c, 1) > .1; cou = (P[:, 1] > haut - .06) & (P[:, 1] < haut); bas = (Xi[:, 1] < haut - .004) & (Xi[:, 1] > haut - .04)
    if bas.sum() < 200: bas = Xi[:, 1] < np.quantile(Xi[:, 1], .15)
    base = np.median(c[peau & cou], 0) if (peau & cou).any() else np.median(c[peau], 0); G = np.clip(np.median(ci[bas], 0) / base, .45, 1.6) if o['couleur'] else np.ones(3); c[peau] = c[peau] * G; cq = np.tile(base * G, (len(Q), 1))
    if o['lumiere']:                                                     # d'ou vient la lumiere, gauche-droite et haut-bas ; le devant garde la teinte du cou
        ax = Vt.mean(0) * [1, 0, 1]; sens = np.sign((Nt * (Vt - ax) * [1, .2, 1]).sum(1)); No = Nt * np.where(sens == 0, 1, sens)[:, None]; d, j = cKDTree(Vt).query(Xi, workers=-1); m = (d < .012) & (No[j, 2] > .1)
        if m.sum() > 500: L = ci[m].mean(1); A = np.c_[np.ones(m.sum()), No[j[m]]]; w = np.linalg.solve(A.T @ A / len(A) + np.diag([0, .05, .05, .05]), A.T @ L / len(A)); k_ = lambda n: np.clip(1 + (n[:, 0] * w[1] + n[:, 1] * w[2]) / np.median(L), .75, 1.2)[:, None]; c = c * k_(n); cq = cq * k_(nq)
    # tete : ni habits ni epaules ; la peau s'efface la ou le corps commence
    fin = np.clip((X[:, 1] - (pente(X) - .015)) / .015, 0, 1); ot = T_['o'] * np.where(e == CORPS_, fin, 1.) * (o['habits'] | (e != HABIT_)); ot = np.where((e == HABIT_) & (X[:, 1] > haut + .06), T_['o'], ot)      # boucles d'oreilles, lunettes
    a = np.clip((pente(P) + .006 - P[:, 1]) / .012, 0, 1) * .97; aq = np.clip((pente(Q) + .006 - Q[:, 1]) / .012, 0, 1) * .97; vers = lambda Y: Y @ R0.T + o0; s = lambda p, x: np.stack([p * x, p * x, np.full(len(p), .0004)], 1); qn = lambda n: tourne(n @ R0.T); m = ot > .004
    N = {'P': np.concatenate([T_['P'][m], vers(P), vers(Q)]), 'c': np.concatenate([T_['c'][m], c, cq]).clip(0, 1), 'o': np.concatenate([ot[m], a, aq]), 's': np.concatenate([T_['s'][m], s(pas, .85), s(pq, .85)]), 'q': np.concatenate([T_['q'][m], qn(n), qn(nq)])}
    ecrire_ply(sortie, N['P'], N['c'], N['o'], N['s'], N['q']); print('OK tete et corps', json.dumps({'tete': int(m.sum()), 'retires': int((~m).sum()), 'corps': len(P), 'cou': len(Q), 'teinte': np.round(G, 2).tolist(), 'haut_du_cou_m': round(float(haut), 3)}))


if __name__ == '__main__':
    try: principal(Path(sys.argv[1]), sys.argv[2], sys.argv[3], json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})
    except ValueError as x: sys.exit(f'Tête et corps : {x}')

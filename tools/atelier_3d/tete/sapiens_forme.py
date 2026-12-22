"""Correction de la forme GNM par Sapiens2, a doser dans le studio (0 a 100 %). worker.
Sapiens2 donne un point 3D par pixel de peau, photo par photo. On cale chaque nuage sur la tete (rotation, echelle, position), on lit l'ecart le long de la normale en chaque sommet, puis :
 - moyenne ponderee des photos (vues de face du point, assez grandes, bien calees) ;
 - la ou les photos se contredisent (nez : aplati de face, saillant de profil) la correction s'efface d'elle-meme.
usage de controle : sapiens_forme.py <dossier tete>"""
import sys, json, numpy as np
from pathlib import Path
from scipy import ndimage as ndi
from scipy.sparse import csr_matrix, diags
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T))
MAX_MM = 5.


def normales(P, F):
    f = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); n = np.zeros_like(P); [np.add.at(n, F[:, k], f) for k in range(3)]; return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def similitude(A, B, u):
    for _ in range(15):
        ma, mb = (A * u[:, None]).sum(0) / u.sum(), (B * u[:, None]).sum(0) / u.sum(); U, S, Vt = np.linalg.svd(((A - ma) * u[:, None]).T @ (B - mb)); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); M = U @ E @ Vt; sc = (S * np.diag(E)).sum() / (u * ((A - ma) ** 2).sum(1)).sum(); r = np.linalg.norm((A - ma) @ M * sc + mb - B, axis=1); u = 1 / (1 + (r / .003) ** 2)
    return ma, mb, M, sc, float(np.median(r))


def correction(R, V):
    """V : tete au repos (repere de la tete, m). Retour (5023, 3) en m et bilan, ou None"""
    from flame_outils import idx, F, reperes
    from studio_serveur import repere
    raw = next(R.glob('travail/9F-bake-uv-*')); F = F.astype(int); face = np.zeros(5023, bool); face[idx('face')] = True; yeux = np.r_[idx('left_eyeball'), idx('right_eyeball')]; face[yeux] = False; E, W, bil = [], [], {}
    for v in json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['vues']:
        f = raw / v / 'sapiens_raw_0.npz'; c = raw / v / 'cam_tete.npz'
        if not f.exists() or not c.exists(): continue
        d = np.load(f); P, seg, al = d['points'].astype(np.float64), d['seg'], d['alpha']; z = np.load(c); X, K = z['Xc'].astype(np.float64), z['K'].astype(np.float64); q = X[:, :2] / X[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2] - d['crop_xy']; h, w = seg.shape
        N = normales(X, F); N *= np.sign((N * (X - X.mean(0))).sum()); vue = -X / np.linalg.norm(X, axis=1, keepdims=True); cs = (N * vue).sum(1); bon = ndi.binary_erosion(np.isin(seg, (3, 24, 25)) & (al > .6), iterations=max(1, int(np.ptp(q[face][:, 0]) / 150))); dedans = (q[:, 0] > 1) & (q[:, 0] < w - 2) & (q[:, 1] > 1) & (q[:, 1] < h - 2)
        qi = np.clip(q, 0, [w - 1, h - 1]); i = np.round(qi).astype(int); ok = face & dedans & (cs > .25) & bon[i[:, 1], i[:, 0]]
        # sommet cache par une autre partie du visage (nez) : son pixel appartient a un sommet nettement plus proche
        zb = cKDTree(q[face]); pas = np.ptp(q[face][:, 0]) / 60; zf = X[face][:, 2]; ok &= np.array([X[j, 2] < zf[nb].min() + .012 if len(nb) else True for j, nb in enumerate(zb.query_ball_point(q, pas))])
        if ok.sum() < 300: continue
        Q = np.stack([ndi.map_coordinates(ndi.gaussian_filter(np.where(np.isfinite(P[..., k]), P[..., k], 0), max(.5, pas / 6)), [qi[:, 1], qi[:, 0]], order=1) for k in range(3)], 1); ma, mb, M, sc, med = similitude(Q[ok], X[ok], np.ones(ok.sum())); Q = (Q - ma) @ M * sc + mb; e = ((Q - X) * N).sum(1); ok &= np.abs(e) < .012
        px = float(np.ptp(q[face][:, 0])); E.append(e); W.append(ok * np.clip(cs, 0, 1) ** 2 * min(1, px / 350) / (1 + (med / .0015) ** 2)); bil[v[:5]] = dict(ecart_mm=round(med * 1000, 1), visage_px=round(px))
    if not E: return None
    E, W = np.stack(E), np.stack(W); s = W.sum(0); m = (E * W).sum(0) / np.maximum(s, 1e-6); va = (W * (E - m) ** 2).sum(0) / np.maximum(s, 1e-6); m = np.where(s > .02, m * m ** 2 / (m ** 2 + va * .5 + .0003 ** 2), 0)
    ed = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); A = csr_matrix((np.ones(2 * len(ed)), (np.r_[ed[:, 0], ed[:, 1]], np.r_[ed[:, 1], ed[:, 0]])), (5023, 5023)); A = (A > 0).astype(float); c = np.clip(s / .15, 0, 1); D = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1))
    a, b = m * c, c.copy()
    for _ in range(6): a, b = .5 * a + .5 * (D @ (A @ a)), .5 * b + .5 * (D @ (A @ b))
    m = np.where(b > .05, a / np.maximum(b, .05), 0) * np.clip(b / .5, 0, 1)
    nez = np.zeros(5023, bool); nez[idx('nose')] = True; dv = cKDTree(V[face]).query(V)[0]; hors = ~face & ~nez & (dv > 0) & (np.linalg.norm(V - V[nez].mean(0), axis=1) > .055); hors[yeux] = False
    dist = lambda S: cKDTree(S).query(V)[0]; t = lambda x, a_, b_: np.clip((x - a_) / (b_ - a_), 0, 1) ** 2 * (3 - 2 * np.clip((x - a_) / (b_ - a_), 0, 1))
    # le nez reste celui des photos : Sapiens2 l'aplatit de face, et la correction y eloignait les reperes
    g = t(dist(V[nez & face]), .002, .014) * t(dist(V[hors]), .002, .014) * t(dist(V[yeux]), .003, .008) * t(dist(reperes(V, [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95])), .001, .006) * face      # fondu : cou, oreilles, crane ; bord des paupieres et ligne des levres intacts
    N = normales(V, F); N *= np.sign((N * (V - V.mean(0))).sum()); return N * (np.clip(m, -MAX_MM / 1000, MAX_MM / 1000) * g)[:, None], bil


if __name__ == '__main__':
    from flame_outils import mp, reperes, idx
    from studio_serveur import repere
    R = Path(sys.argv[1]); raw = next(R.glob('travail/9F-bake-uv-*')); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); X = np.load(raw / fo['principale'] / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o, R0 = repere(X); V = (X - o) @ R0; D, b = correction(R, V); n = np.linalg.norm(D, axis=1) * 1000; print(R.name, b)
    print('  deplacement mm : visage mediane %.2f max %.1f ; nez %.2f ; levres %.2f ; front %.2f' % (np.median(n[idx('face')]), n.max(), np.median(n[idx('nose')]), np.median(n[idx('lips')]), np.median(n[idx('forehead')])))

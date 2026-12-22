"""Nez : cale les ailes, la base et la pointe du nez FLAME sur les reperes MediaPipe de toutes les photos a la fois, avant la projection des photos
(sinon les narines et l'ombre des ailes se peignent a cote de leur relief). worker.   usage : nez_forme.py <RAW> [reglages json]
Un seul deplacement, dans le repere de la tete, donc commun au repos et aux expressions ; yeux, levres et haut de l'arete tenus en place.
A passer apres paupieres.py. Reecrit RAW/<vue>/cam_tete.npz et cam_tete_repos.npz (originaux gardes en *_avant_nez.npz)."""
import sys, json, shutil, numpy as np
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, reperes
from studio_serveur import repere
import paupieres as pa
REG = dict(force=1.0, max_mm=5.0, symetrie=.5, largeur_mm=7.0, lissage=.02, tenue_z=1500.0)
IDS = [4, 5, 195, 2, 97, 326, 98, 327, 129, 358]; MIR = [0, 1, 2, 3, 5, 4, 7, 6, 9, 8]; MILIEU = [0, 1, 2, 3]
FIXE = [168, 6, 0, 37, 267, 61, 291, 133, 362, 145, 374, 153, 380, 154, 381]


def poids(V):
    """influence de chaque repere sur chaque sommet (m), nulle sur les yeux et leurs bords, faible sur les levres"""
    from flame_outils import ROW
    fx = [i for i in FIXE if i in ROW]; P = reperes(V, IDS + fx); s = REG['largeur_mm'] / 1000; W = np.exp(-((V[:, None] - P[None]) ** 2).sum(-1) / (2 * s * s))
    for c in ('left_eyeball', 'right_eyeball'): g = idx(c); r = np.linalg.norm(V - V[g].mean(0), axis=1); W *= np.clip((r - .016) / .006, 0, 1)[:, None]
    W[idx('lips')] *= .3; return W, len(fx)


def champ(V, d3):
    W, nf = poids(V); Wp = reperes(W, IDS + [i for i in FIXE if i in pa.ROW]); d = np.concatenate([d3, np.zeros((nf, 3))])
    return W @ np.linalg.solve(Wp.T @ Wp + REG['lissage'] * np.eye(len(d)), Wp.T @ d)


def resoudre(S, pr):
    """deplacement de chaque repere (repere tete, m) : moindres carres robustes sur les photos, profondeur tenue, en partie symetrique"""
    d3 = np.zeros((len(IDS), 3)); w = np.array([(2. if s['v'] == pr else 1.) * (.1 + s['face']) ** 2 * min(1., s['D'] / 150) for s in S])
    for k in range(len(IDS)):
        r = np.ones(len(S)); x = np.zeros(3)
        for _ in range(12):
            A = np.diag([.3, .3, REG['tenue_z']]) * 1e-1; b = np.zeros(3)
            for s, w_, r_ in zip(S, w, r): J = s['J'][k] / s['D'] / .01; A += w_ * r_ * J.T @ J * 1e-4; b += w_ * r_ * J.T @ (s['e'][k] / s['D'] / .01) * 1e-4
            x = np.linalg.solve(A, b); e = np.array([np.linalg.norm(s['e'][k] - s['J'][k] @ x) / s['D'] for s in S]); r = 1 / np.maximum(e / .015, 1)
        d3[k] = x
    m = d3[MIR] * [-1, 1, 1]; d3 = (1 - REG['symetrie'] / 2) * d3 + REG['symetrie'] / 2 * m; d3[2] *= .5               # 195 : glisse librement le long de l'arete, peu sur
    n = np.linalg.norm(d3, axis=1, keepdims=True); return d3 * REG['force'] * np.minimum(1, REG['max_mm'] / 1000 / np.maximum(n, 1e-9))


if __name__ == '__main__':
    raw = Path(sys.argv[1]); REG.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']
    vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; av = lambda v, n: raw / v / f'{n}_avant_nez.npz'
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            p = raw / v / f'{n}.npz'
            if 'nez' not in np.load(p).files or not av(v, n).exists(): shutil.copy2(p, av(v, n))
    S = pa.residus(raw, vues, IDS, '_avant_nez'); ec = lambda s: float(np.linalg.norm(s['e'], axis=1).mean() / s['D'])
    bon = [s for s in S if s['v'] == pr or (s['nez'] < .08 and s['face'] > .5)]; d3 = resoudre(bon, pr)
    z = np.load(av(pr, 'cam_tete_repos')); X = z['Xc'].astype(np.float64); o0, R0 = repere(X); D = champ((X - o0) @ R0, d3)
    def pose(X, f): o, R = repere(X); return X + f * D @ R.T
    def note(f):
        q = []
        for s in bon: c = np.load(av(s['v'], 'cam_tete')); X_ = c['Xc'].astype(np.float64); q.append(np.linalg.norm(pa.mp(raw / s['v'])[IDS] - proj(reperes(pose(X_, f), IDS), c['K'].astype(np.float64)), axis=1).mean() / s['D'])
        a = [ec(s) for s in bon]; return np.average(q, weights=[2. if s['v'] == pr else 1. for s in bon]) + 2 * max(0., max(np.array(q) - a) - .003)
    f = float(min(np.linspace(0, 1.4, 15), key=note))
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            c = dict(np.load(av(v, n))); c['Xc'] = pose(c['Xc'].astype(np.float64), f).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['nez'] = np.float32(f); np.savez(raw / v / f'{n}.npz', **c)
    ap = pa.residus(raw, vues, IDS); rp = dict(vues_utilisees=[s['v'] for s in bon], dosage=round(f, 2), deplacement_mm={str(i): (1000 * f * x).round(1).tolist() for i, x in zip(IDS, d3)}, deplacement_max_mm=round(float(1000 * f * np.linalg.norm(D, axis=1).max()), 2), ecart_pct={s['v']: [round(100 * ec(s), 1), round(100 * ec(t), 1)] for s, t in zip(S, ap)})
    (raw / 'nez.json').write_text(json.dumps(rp, indent=1)); print('OK nez', json.dumps(rp))

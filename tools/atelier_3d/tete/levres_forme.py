"""Levres calees sur les reperes de toutes les photos a la fois (largeur, epaisseur, hauteur de la bouche). worker.
usage : levres_forme.py <RAW> [reglages json]     A passer apres visage_contour.py. Originaux gardes en *_avant_levres.npz.
L'expression change d'une photo a l'autre : seul l'ecart commun est corrige, et seulement s'il ameliore aussi une photo cachee."""
import sys, json, shutil, numpy as np
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, reperes, ROW
from studio_serveur import repere
import paupieres as pa, nez_forme as nf
PAIRES = [(61, 291), (40, 270), (39, 269), (37, 267), (91, 321), (181, 405), (84, 314), (78, 308), (81, 311), (178, 402)]; MIL = [0, 17, 13, 14]
IDS = [i for i in MIL if i in ROW] + [x for p in PAIRES if p[0] in ROW and p[1] in ROW for x in p]; m = {a: b for p in PAIRES for a, b in (p, p[::-1])}; MIR = [IDS.index(m.get(i, i)) for i in IDS]
REG = dict(max_mm=3.0, symetrie=.7, largeur_mm=5.0, lissage=.05, tenue_z=1500.)


def champ(V, d3):
    s = REG['largeur_mm'] / 1000; fx = [i for i in (2, 97, 326, 98, 327, 152, 18, 200) if i in ROW]; P = reperes(V, IDS + fx); W = np.exp(-((V[:, None] - P[None]) ** 2).sum(-1) / (2 * s * s)); W[idx('nose')] *= .15; Wp = reperes(W, IDS + fx); d = np.concatenate([d3, np.zeros((len(fx), 3))]); return W @ np.linalg.solve(Wp.T @ Wp + REG['lissage'] * np.eye(len(d)), Wp.T @ d)


def resoudre(S, pr):
    d3 = np.zeros((len(IDS), 3)); w = np.array([(2. if s['v'] == pr else 1.) * (.1 + s['face']) ** 2 * min(1., s['D'] / 150) for s in S])
    for k in range(len(IDS)):
        r = np.ones(len(S)); x = np.zeros(3)
        for _ in range(12):
            A = np.diag([.3, .3, REG['tenue_z']]) * 1e-1; b = np.zeros(3)
            for s, w_, r_ in zip(S, w, r): J = s['J'][k] / s['D'] / .01; A += w_ * r_ * J.T @ J * 1e-4; b += w_ * r_ * J.T @ (s['e'][k] / s['D'] / .01) * 1e-4
            x = np.linalg.solve(A, b); e = np.array([np.linalg.norm(s['e'][k] - s['J'][k] @ x) / s['D'] for s in S]); r = 1 / np.maximum(e / .015, 1)
        d3[k] = x
    d3 = (1 - REG['symetrie'] / 2) * d3 + REG['symetrie'] / 2 * d3[MIR] * [-1, 1, 1]; n = np.linalg.norm(d3, axis=1, keepdims=True); return d3 * np.minimum(1, REG['max_mm'] / 1000 / np.maximum(n, 1e-9))


if __name__ == '__main__':
    raw = Path(sys.argv[1]); REG.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; av = lambda v, n: raw / v / f'{n}_avant_levres.npz'
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            if not av(v, n).exists() or 'levres' not in np.load(raw / v / f'{n}.npz').files: shutil.copy2(raw / v / f'{n}.npz', av(v, n))
    S = pa.residus(raw, vues, IDS, '_avant_levres'); bon = [s for s in S if s['v'] == pr or (s['nez'] < .08 and s['face'] > .6)]; X = np.load(av(pr, 'cam_tete_repos'))['Xc'].astype(np.float64); o0, R0 = repere(X); V0 = (X - o0) @ R0
    def err(s, D, f): c = np.load(av(s['v'], 'cam_tete')); X_ = c['Xc'].astype(np.float64); R = repere(X_)[1]; return float(np.linalg.norm(pa.mp(raw / s['v'])[IDS] - proj(reperes(X_ + f * D @ R.T, IDS), c['K'].astype(np.float64)), axis=1).mean() / s['D'])
    e0 = {s['v']: err(s, np.zeros((5023, 3)), 0) for s in bon}; F_ = (.35, .7, 1.); ca = {}
    if len(bon) >= 2:
        for s in bon: D = champ(V0, resoudre([t for t in bon if t is not s], pr)); ca[s['v']] = {f: err(s, D, f) for f in F_}
    g = {f: np.mean([c[f] - e0[v] for v, c in ca.items()]) for f in F_} if ca else {}; f = min(g, key=g.get) if g and min(g.values()) < -.001 else 0.; D = champ(V0, resoudre(bon, pr)) if f else np.zeros((5023, 3))
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            c = dict(np.load(av(v, n))); X = c['Xc'].astype(np.float64); c['Xc'] = (X + f * D @ repere(X)[1].T).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['levres'] = np.float32(f); np.savez(raw / v / f'{n}.npz', **c)
    p = lambda x: round(100 * x, 2); rp = dict(force=f, ecart_pct_avant={v: p(e) for v, e in e0.items()}, photo_cachee={v: {str(k): p(x) for k, x in c.items()} for v, c in ca.items()}, ecart_pct_apres={s['v']: p(err(s, D, f)) for s in bon}, deplacement_max_mm=round(float(1000 * f * np.linalg.norm(D, axis=1).max()), 1)); (raw / 'levres.json').write_text(json.dumps(rp, indent=1)); print('OK levres', json.dumps(rp))

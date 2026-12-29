"""Hauteur du crane : le haut de la tete, cache par les cheveux, est devine par le moteur de forme. On l'abaisse s'il ne laisse pas la place aux cheveux sur les photos. worker.
usage : crane_forme.py <RAW> <tete (dossier)> [reglages json]     A passer apres nez_forme.py. Originaux gardes en *_avant_crane.npz.
Ce sont les photos ou les cheveux sont le plus plats ou attaches qui decident (les deux plus faibles epaisseurs). Visage, front et oreilles ne bougent pas ; on n'agrandit jamais."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, shutil, subprocess, numpy as np, cv2
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, reperes
from studio_serveur import repere, chemin_photo, dossiers
REG = dict(epaisseur_mm=6.0, max_mm=14.0, ouverture=40)
PY = Path((moteur('SAFE-Hair') + '/venv/Scripts/python.exe'))


def poids(V):
    """0 jusqu'a la naissance des cheveux, 1 au sommet"""
    y0 = reperes(V, [105, 334])[:, 1].mean() + .035; y1 = V[idx('scalp')][:, 1].max(); w = np.clip((V[:, 1] - y0) / (y1 - y0), 0, 1); w = w * w * (3 - 2 * w); return w


def epaisseur(V, o, R, K, m, x0, y0, k):
    """mm entre le contour du crane et le haut des cheveux, autour de la verticale de la tete ; None si le haut est coupe"""
    pr = lambda Y: (proj(Y @ R.T + o, K) - [x0, y0]) * k; s = V[idx('scalp')]; c3 = np.r_[0, s[:, 1].max() * .4, s[:, 2].mean()]; c, h = pr(np.stack([c3, c3 + [0, .05, 0]])); mm = np.linalg.norm(h - c) / 50; a = np.arctan2(*(h - c)[[0, 1]] * [1, -1]); q = pr(s)
    dd = lambda p: (np.hypot(*(p - c).T), np.angle(np.exp(1j * (np.arctan2((p - c)[:, 0], -(p - c)[:, 1]) - a)))); rs, ts = dd(q); ys, xs = np.nonzero(m); rm, tm = dd(np.c_[xs, ys].astype(float)); e = []
    for t in np.radians(np.arange(-REG['ouverture'], REG['ouverture'] + 1, 8)):
        i, j = abs(ts - t) < .09, abs(tm - t) < .05
        if i.sum() < 3 or j.sum() < 10: continue
        r = np.percentile(rm[j], 99); p = c + r * np.array([np.sin(t + a), -np.cos(t + a)])
        if p[1] < 5 or p[0] < 5 or p[0] > m.shape[1] - 6: continue
        e.append((r - rs[i].max()) / mm)
    return float(np.median(e)) if len(e) >= 4 and mm > .3 else None


if __name__ == '__main__':
    raw, R_ = Path(sys.argv[1]), Path(sys.argv[2]); REG.update(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; rg = json.load(open(R_ / 'reglages.json', encoding='utf-8')) if (R_ / 'reglages.json').exists() else dossiers(R_.name)[3]
    av = lambda v, n: raw / v / f'{n}_avant_crane.npz'; ta, bo = [], {}
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            if not av(v, n).exists() or 'crane' not in np.load(raw / v / f'{n}.npz').files: shutil.copy2(raw / v / f'{n}.npz', av(v, n))
        d = np.load(av(v, 'cam_tete')); q = proj(d['Xc'].astype(np.float64), d['K'].astype(np.float64)); ph = str(chemin_photo(rg, v, R_.name)); H, W = cv2.imread(ph).shape[:2]; f = q[idx('face')]; n = max(np.ptp(f, 0)); cx, cy = f.mean(0); b = [int(max(0, cx - 1.5 * n)), int(max(0, cy - 1.8 * n)), int(min(W, cx + 1.5 * n)), int(min(H, cy + 1.2 * n))]; bo[v] = b; ta.append([ph, *b, str(raw / v / 'cheveux_masque.png')])
    tj = raw / 'masques.json'; tj.write_text(json.dumps(ta), encoding='utf-8'); r = subprocess.run([str(PY), str(T / 'masques_cheveux.py'), str(tj)], capture_output=True, text=True, env={**os.environ, 'PYTHONUTF8': '1', 'HF_HUB_OFFLINE': '1'})
    if r.returncode: raise SystemExit('masques : ' + r.stderr[-400:])
    def mesure(h):
        o_ = {}
        for v in vues:
            d = np.load(av(v, 'cam_tete')); X = d['Xc'].astype(np.float64); o, R = repere(X); V = (X - o) @ R; V = V - np.array([0, 1, 0]) * (h / 1000 * poids(V))[:, None]; m = cv2.imread(str(raw / v / 'cheveux_masque.png'), 0) > 127; b = bo[v]; e = epaisseur(V, o, R, d['K'].astype(np.float64), m, b[0], b[1], m.shape[1] / (b[2] - b[0]))
            if e is not None: o_[v] = round(e, 1)
        return o_
    e0 = mesure(0); bas = sorted(e0.values())[:2]; h = float(np.clip(REG['epaisseur_mm'] - np.mean(bas), 0, REG['max_mm'])) if len(bas) else 0.
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            c = dict(np.load(av(v, n))); X = c['Xc'].astype(np.float64); o, R = repere(X); V = (X - o) @ R; c['Xc'] = (X - (h / 1000 * poids(V))[:, None] * R[:, 1]).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['crane'] = np.float32(h); np.savez(raw / v / f'{n}.npz', **c)
    rp = dict(abaisse_mm=round(h, 1), epaisseur_cheveux_mm=e0, apres=mesure(h)); (raw / 'crane.json').write_text(json.dumps(rp, indent=1)); print('OK crane', json.dumps(rp))

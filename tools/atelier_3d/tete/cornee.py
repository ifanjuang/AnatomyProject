"""Cornee : calotte transparente tres lisse devant chaque oeil GNM (normales bombees, rayon 7,8 mm sur l'iris). worker.
usage : cornee.py <cam.npz> <dossier sortie>"""
import sys, numpy as np
from pathlib import Path
from PIL import Image
T = Path(__file__).parent; sys.path.insert(0, str(T)); from cils import unit, glb
from flame_outils import idx
from studio_serveur import repere
import gnm_yeux as gy
X = np.load(sys.argv[1])['Xc'].astype(np.float64); O = Path(sys.argv[2]); O.mkdir(parents=True, exist_ok=True); o0, R0 = repere(X); V = (X - o0) @ R0; up = np.array([0., 1., 0.]); Ps, Ns, Us, Fs = [], [], [], []; nr, na = 34, 72
for j, s in enumerate(('left', 'right')):
    g = idx(f'{s}_eyeball'); o = V[g].mean(0); av = g[V[g, 2] > V[g, 2].mean()]; q = np.linalg.lstsq(np.c_[2 * V[av], np.ones(len(av))], (V[av] ** 2).sum(1), rcond=None)[0]; C, r = q[:3], np.sqrt(q[3] + (q[:3] ** 2).sum())
    po = unit(V[gy.POLES[s]] - o); a, b = gy.base(po, up); th = np.radians(62) * np.linspace(0, 1, nr)[:, None]; ph = 2 * np.pi * np.arange(na)[None] / na; di = np.cos(th)[..., None] * po + np.sin(th)[..., None] * (np.cos(ph)[..., None] * a + np.sin(ph)[..., None] * b)
    P = (C + di * (r + 1e-4)).reshape(-1, 3); u, v, _ = gy.uv_oeil(P, o, V[gy.POLES[s]], up); g_ = unit(po * np.array([1., 0., 1.])); r_, h_ = gy.base(g_, up); t = np.clip((.50 - np.hypot(u, v)) / .16, 0, 1); t = (t * t * (3 - 2 * t))[:, None]      # regard suppose horizontal, comme dans le rendu
    l = (u[:, None] * r_ + v[:, None] * h_) * gy.RG * (1 + t * (.0145 / .0078 - 1)) / .0145; n = unit(l + g_ * np.sqrt(np.maximum(1 - (l ** 2).sum(1, keepdims=True), .04)))
    i = np.arange(nr * na).reshape(nr, na) + j * nr * na; i2 = np.roll(i, -1, 1); q = np.stack([i[:-1], i[1:], i2[1:], i2[:-1]], -1).reshape(-1, 4); Ps.append(P); Ns.append(n); Us.append(np.full((len(P), 2), .5)); Fs.append(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]))
px = lambda c, n: (Image.fromarray(np.full((4, 4, len(c)), c, np.uint8)).save(O / n), O / n)[1]; a, b, c = px((255, 255, 255, 10), '_c.png'), px((128, 128, 255), '_n.png'), px((0, 8, 0), '_m.png')
glb(O / 'cornee.glb', *[np.concatenate(v) for v in (Ps, Ns, Us, Fs)], a, b, c, 'cornee'); [p.unlink() for p in (a, b, c)]; print('OK cornee')

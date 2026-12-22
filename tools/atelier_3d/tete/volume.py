"""Controle du volume du visage : le maillage est compare au relief que Sapiens2 mesure sur chaque photo (jamais utilise pour le calage). worker.
usage : volume.py <image.jpg> <nom>=<RAW> ...     Ecart signe en mm le long de la normale (+ : la mesure est devant le maillage), mediane des photos, par zone."""
import sys, json, numpy as np, cv2
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, F, reperes
from studio_serveur import repere
Vis = np.zeros(5023, bool); Vis[idx('face')] = True
for k in ('left_eyeball', 'right_eyeball'): Vis[idx(k)] = False


def caler(A, B, w):
    """similitude A -> B ponderee"""
    w = w / w.sum(); a, b = (w[:, None] * A).sum(0), (w[:, None] * B).sum(0); U, S, Vt = np.linalg.svd((w[:, None] * (A - a)).T @ (B - b)); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); s = (S * np.diag(E)).sum() / (w * ((A - a) ** 2).sum(1)).sum(); return s, U @ E @ Vt, a, b


def ecart(raw, masques=None):
    raw = Path(raw); mj = Path(masques or raw) / 'masques_visage.json'; cl = {Path(t[5]).parent.name: (np.array(t[1:5]), cv2.imread(t[5], 0)) for t in json.loads(mj.read_text(encoding='utf-8'))} if mj.exists() else {}; fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); O = []
    for v in fo['vues']:
        c, s = raw / v / 'cam_tete.npz', raw / v / 'sapiens_raw_0.npz'
        if not c.exists() or not s.exists(): continue
        c, s = np.load(c), np.load(s); X = c['Xc'].astype(np.float64); N = np.zeros_like(X); fn = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); [np.add.at(N, F[:, i], fn) for i in range(3)]; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12; dv = X / np.linalg.norm(X, axis=1, keepdims=True); f = -(N * dv).sum(1); f = f if np.median(f[Vis]) > -9 else f
        if np.median(N[idx('nose')] @ [0, 0, 1]) > 0: N, f = -N, -f
        p = (proj(X, c['K'].astype(np.float64)) - s['crop_xy']).round().astype(int); h, w = s['alpha'].shape; ok = Vis & (f > .45) & (p[:, 0] > 2) & (p[:, 1] > 2) & (p[:, 0] < w - 3) & (p[:, 1] < h - 3); i = np.nonzero(ok)[0]; P = s['points'].astype(np.float64); k = max(1, int(np.ptp(p[i, 0]) / 200)); q = np.stack([np.median(P[y - k:y + k + 1, x - k:x + k + 1].reshape(-1, 3), 0) if min(x, y) > k else P[y, x] for x, y in p[i]]); al = s['alpha'][p[i, 1], p[i, 0]] > .9; mo = np.isfinite(q).all(1) & al & (abs(q[:, 2] - np.median(q[al, 2])) < .35 * np.ptp(q[al, :2])); i, q = i[mo], q[mo]
        if v in cl:                                                     # cheveux, cou et bord du visage exclus
            b_, g = cl[v]; u = proj(X[i], c['K'].astype(np.float64)); k_ = g.shape[1] / (b_[2] - b_[0]); u = ((u - b_[:2]) * k_).round().astype(int); in_ = (u[:, 0] >= 0) & (u[:, 1] >= 0) & (u[:, 0] < g.shape[1]) & (u[:, 1] < g.shape[0]); g = cv2.erode((g == 1).astype(np.uint8), np.ones((9, 9))); t = np.zeros(len(i), bool); t[in_] = g[u[in_, 1], u[in_, 0]] > 0; i, q = i[t], q[t]
        if len(i) < 300: continue
        W = np.ones(len(i))
        for _ in range(12): s_, R, a, b = caler(q, X[i], W * f[i]); Y = (q - a) @ R * s_ + b; e = ((Y - X[i]) * N[i]).sum(1) * 1000; W = 1 / np.maximum(abs(e) / 2, 1)
        E = np.full(5023, np.nan); E[i] = e; O.append(E)
    return np.array(O), np.load(raw / fo['principale'] / 'cam_tete_repos.npz')['Xc'].astype(np.float64)


def zones(X):
    o, R = repere(X); V = (X - o) @ R; L = dict(zip((105, 334, 61, 291, 17, 2), reperes(V, [105, 334, 61, 291, 17, 2]))); y = (L[105][1] + L[334][1]) / 2; z = {}; nez = np.zeros(5023, bool); nez[idx('nose')] = True; lev = np.zeros(5023, bool); lev[idx('lips')] = True; Vv = Vis & ~nez & ~lev
    z['front'] = Vv & (V[:, 1] > y); z['nez'] = nez; z['levres'] = lev; z['menton'] = Vv & (V[:, 1] < L[17][1]) & (abs(V[:, 0]) < .03); z['joues'] = Vv & (V[:, 1] < L[2][1] + .03) & (abs(V[:, 0]) > .028); return z, V


if __name__ == '__main__':
    im = []
    for a in sys.argv[2:]:
        n, raw = a.split('=', 1); raw, _, mq = raw.partition('|'); O, X = ecart(raw, mq or None); m = np.nanmedian(O, 0); z, V = zones(X); nb = np.isfinite(O).sum(0); r = {k: (round(float(np.nanmedian(m[i])), 1), round(float(np.sqrt(np.nanmean(m[i] ** 2))), 1)) for k, i in z.items()}; print(f'{n:22s} photos {len(O)} | ecart type {np.sqrt(np.nanmean(m ** 2)):.2f} mm | ' + ' '.join(f'{k} {a_:+.1f} ({b_})' for k, (a_, b_) in r.items()))
        T_ = 380; pan = []
        for yaw in (0, 60):
            t = np.radians(yaw); Q = np.array([[np.cos(t), 0, -np.sin(t)], [0, 1, 0], [np.sin(t), 0, np.cos(t)]]); W = (V - [0, -.03, 0]) @ Q.T; p = np.c_[W[:, 0] * 2100 + T_ / 2, -W[:, 1] * 2100 + T_ / 2]; N = np.cross(W[F[:, 1]] - W[F[:, 0]], W[F[:, 2]] - W[F[:, 0]]); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12; g = np.full((T_, T_, 3), 30, np.uint8)
            for f in np.argsort(W[F].mean(1)[:, 2]):
                if N[f, 2] <= 0: continue
                e = m[F[f]].mean(); s = .45 + .55 * max(0, N[f] @ [.3, .4, .86]); c = np.array([110, 110, 110]) if np.isnan(e) else np.array([200, 200, 200]) - np.clip(e / 5, -1, 1) * np.array([170, 90, -40]) if e > 0 else np.array([200, 200, 200]) + np.clip(e / 5, -1, 1) * np.array([-40, 90, 170]); cv2.fillConvexPoly(g, p[F[f]].astype(np.int32), [int(x) for x in np.clip(c * s, 0, 255)])
            pan.append(g)
        g = np.hstack(pan); cv2.putText(g, n, (6, 18), 0, .5, (120, 220, 255), 1, cv2.LINE_AA); im.append(g)
    n = 2; im += [np.zeros_like(im[0])] * (-len(im) % n); cv2.imwrite(sys.argv[1], np.vstack([np.hstack(im[i:i + n]) for i in range(0, len(im), n)]))

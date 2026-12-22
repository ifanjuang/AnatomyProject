"""Front, joues, machoire et menton cales sur le contour du visage dans toutes les photos a la fois. worker.
usage : visage_contour.py <RAW> <dossier tete> [reglages json]     A passer apres nez_dos.py. Originaux gardes en *_avant_contour.npz.
Un seul deplacement (repere de la tete), symetrique en partie ; yeux, levres, nez et oreilles tenus. Un bord cache par des cheveux ne compte pas.
La force est choisie en cachant une photo a la fois : si les autres n'ameliorent pas la photo cachee, la forme est gardee."""
import sys, os, json, shutil, subprocess, numpy as np, cv2
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, F
from studio_serveur import repere, chemin_photo, dossiers
from crane_forme import PY
REG = dict(max_mm=5.0, portee_mm=10.0, sigma_mm=16.0, ridge=.35, symetrie=.8, passes=3, cou=.35, cheveux=.7)
hors = np.zeros(5023, bool); hors[idx('neck')] = True; hors[idx('boundary')] = True; fixe = np.zeros(5023, bool)
for k in ('left_eyeball', 'right_eyeball', 'left_ear', 'right_ear', 'nose', 'lips', 'eye_region'): fixe[idx(k)] = True
oeil = np.zeros(5023, bool); oeil[idx('left_eyeball')] = True; oeil[idx('right_eyeball')] = True; oeil[idx('left_ear')] = True; oeil[idx('right_ear')] = True


def points(v, X):
    """bord du maillage -> (sommet, direction dans le repere tete, ecart en mm au bord de la photo, poids)"""
    o, R = repere(X); K, b, m = v['K'], v['b'], v['m']; k = m.shape[1] / (b[2] - b[0]); q = (proj(X, K) - b[:2]) * k; g = np.zeros(m.shape, np.uint8); [cv2.fillConvexPoly(g, t.astype(np.int32), 255) for t in q[F[~(hors | oeil)[F].any(1)]]]
    N = np.zeros_like(X); fn = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); [np.add.at(N, F[:, i], fn) for i in range(3)]; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12; bordv = (abs((N * X).sum(1) / np.linalg.norm(X, axis=1)) < .45) & ~hors & ~oeil; iv = np.nonzero(bordv)[0]
    c = max(cv2.findContours(g, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=len)[:, 0].astype(float); D = cv2.GaussianBlur(cv2.distanceTransform(g, cv2.DIST_L2, 5) - cv2.distanceTransform(255 - g, cv2.DIST_L2, 5), (0, 0), 3); gx, gy = cv2.Sobel(D, cv2.CV_32F, 1, 0), cv2.Sobel(D, cv2.CV_32F, 0, 1); out = []
    for p in c[::max(1, len(c) // 260)]:
        x, y = p.astype(int); n = -np.array([gx[y, x], gy[y, x]], float); l = np.linalg.norm(n)
        if l < 1e-3: continue
        n /= l; e = np.linalg.norm(q[iv] - p, axis=1); j = iv[e.argmin()]; mm = K[0, 0] * k / X[j, 2] / 1000
        if e.min() > 7 * mm: continue
        s = np.arange(-REG['portee_mm'] - 1, REG['portee_mm'] + 1.01, .5); z = (p + np.outer(s * mm, n)).round().astype(int); ok = (z[:, 0] >= 2) & (z[:, 1] >= 2) & (z[:, 0] < m.shape[1] - 2) & (z[:, 1] < m.shape[0] - 2)
        if not ok.all(): continue
        w = m[z[:, 1], z[:, 0]]; vis = w == 1
        if not vis[0] or vis[-1]: continue
        t = np.nonzero(vis)[0].max(); ap = w[t + 1:t + 4]
        if not vis[:t + 1].mean() > .95 or len(ap) < 2: continue
        po = 1. if (ap == 0).all() else REG['cou'] if (ap == 3).all() and n[1] > .5 else REG['cheveux'] if (ap == 2).all() and s[t] > .4 else 0.      # cheveux au bord : le vrai contour est au moins la ; la peau vue hors du maillage dit qu'il est trop etroit, l'inverse ne dit rien
        if po and abs(s[t] + .25) < REG['portee_mm']: out.append((j, np.r_[n, 0] @ R, s[t] + .25, po))
    return out


def base(V):
    """centres de deplacement repartis sur la tete (sans cou), paires symetriques"""
    c = np.nonzero(~hors & ~oeil & (V[:, 2] > V[:, 2].max() - .12))[0]; P = V[c]; s = [int(np.argmax(P[:, 2]))]; d = np.linalg.norm(P - P[s[0]], axis=1)
    while d.max() > .013 and len(s) < 160: s.append(int(d.argmax())); d = np.minimum(d, np.linalg.norm(P - P[s[-1]], axis=1))
    C = P[s]; B = np.exp(-((V[:, None] - C[None]) ** 2).sum(-1) / (2 * (REG['sigma_mm'] / 1000) ** 2)); B[hors & (V[:, 1] < V[:, 1].min() + .03)] = 0; return B


def ajuster(vues, X0, force=1.):
    """deplacement par sommet (mm, repere tete) a partir des vues donnees"""
    o, R = repere(X0); V = (X0 - o) @ R; B = base(V); n = B.shape[1]; D = np.zeros((5023, 3)); fx = np.nonzero(fixe)[0][::4]; mir = np.exp(0) * 0
    from scipy.spatial import cKDTree
    j = cKDTree(V).query(V * [-1, 1, 1])[1]
    for _ in range(REG['passes']):
        L, y, w = [], [], []
        for v in vues:
            o_, R_ = repere(v['X']); pt = points(v, v['X'] + D / 1000 @ R_.T)
            for i, d, e, po in pt: L.append(np.kron(B[i], d)); y.append(e + D[i] @ d); w.append(po / np.sqrt(max(len(pt), 30)) * np.sqrt(60) / max(1, abs(e) / 3))
        if len(L) < 15: return None
        A = np.array(L) * np.sqrt(np.array(w))[:, None]; b = np.array(y) * np.sqrt(np.array(w)); H = A.T @ A + REG['ridge'] * np.eye(3 * n); G = B[fx].T @ B[fx] * .6; H += np.kron(G, np.eye(3)); x = np.linalg.solve(H, A.T @ b).reshape(n, 3); E = B @ x
        M = E[j] * [-1, 1, 1]; E = (1 - REG['symetrie'] / 2) * E + REG['symetrie'] / 2 * M; l = np.linalg.norm(E, axis=1, keepdims=True); D = E * np.minimum(1, REG['max_mm'] / np.maximum(l, 1e-9)); D[oeil] = 0
    return D * force


def erreur(v, D): o, R = repere(v['X']); p = points(v, v['X'] + D / 1000 @ R.T); return (float(np.average([abs(a[2]) for a in p], weights=[a[3] for a in p])), len(p)) if len(p) >= 12 else (None, len(p))


if __name__ == '__main__':
    raw, R_ = Path(sys.argv[1]), Path(sys.argv[2]); REG.update(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); rg = json.load(open(R_ / 'reglages.json', encoding='utf-8')) if (R_ / 'reglages.json').exists() else dossiers(R_.name)[3]; vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; av = lambda v, n: raw / v / f'{n}_avant_contour.npz'; ta, S = [], []
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            if not av(v, n).exists() or 'contour' not in np.load(raw / v / f'{n}.npz').files: shutil.copy2(raw / v / f'{n}.npz', av(v, n))
        d = np.load(av(v, 'cam_tete')); X = d['Xc'].astype(np.float64); K = d['K'].astype(np.float64); ph = str(chemin_photo(rg, v, R_.name)); H, W = cv2.imread(ph).shape[:2]; f = proj(X, K)[idx('face')]; n = max(np.ptp(f, 0)); cx, cy = f.mean(0); b = [int(max(0, cx - n)), int(max(0, cy - n)), int(min(W, cx + n)), int(min(H, cy + n))]; ta.append([ph, *b, str(raw / v / 'classes.png')]); S.append(dict(v=v, X=X, K=K, b=b))
    tj = raw / 'masques_visage.json'; tj.write_text(json.dumps(ta), encoding='utf-8'); r = subprocess.run([str(PY), str(T / 'masques_visage.py'), str(tj)], capture_output=True, text=True, env={**os.environ, 'PYTHONUTF8': '1', 'HF_HUB_OFFLINE': '1'})
    if r.returncode: raise SystemExit('masques : ' + r.stderr[-400:])
    for s in S: s['m'] = cv2.imread(str(raw / s['v'] / 'classes.png'), 0)
    X0 = np.load(av(fo['principale'], 'cam_tete_repos'))['Xc'].astype(np.float64); Z = np.zeros((5023, 3)); e0 = {s['v']: erreur(s, Z) for s in S}; lus = [s for s in S if e0[s['v']][0] is not None]; cache = {}
    if len(lus) >= 2:
        for s in lus:
            D = ajuster([t for t in lus if t is not s], X0)
            if D is not None: cache[s['v']] = {f: erreur(s, D * f)[0] for f in (.4, .7, 1.)}
    g = {f: np.mean([(c[f] if c[f] is not None else e0[v][0]) - e0[v][0] for v, c in cache.items()]) for f in (.4, .7, 1.)} if cache else {}; f = min(g, key=g.get) if g and min(g.values()) < -.05 else 0.; D = ajuster(lus, X0) if f else None; D = D * f if D is not None else Z
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            c = dict(np.load(av(v, n))); X = c['Xc'].astype(np.float64); R = repere(X)[1]; c['Xc'] = (X + D / 1000 @ R.T).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['contour'] = np.float32(f); np.savez(raw / v / f'{n}.npz', **c)
    rp = dict(force=f, points={v: e[1] for v, e in e0.items()}, ecart_mm_avant={v: e[0] and round(e[0], 2) for v, e in e0.items()}, photo_cachee={v: {str(k): x and round(x, 2) for k, x in c.items()} for v, c in cache.items()}, ecart_mm_apres={s['v']: (lambda e: e and round(e, 2))(erreur(s, D)[0]) for s in S}, deplacement_max_mm=round(float(np.linalg.norm(D, axis=1).max()), 1)); (raw / 'contour.json').write_text(json.dumps(rp, indent=1)); print('OK contour', json.dumps(rp))

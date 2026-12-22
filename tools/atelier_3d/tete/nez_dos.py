"""Dos du nez : sa profondeur est lue sur le contour des photos de profil (de face elle ne se voit pas : le nez sortait creux). worker.
usage : nez_dos.py <RAW> <dossier tete> [reglages json]     A passer apres nez_forme.py. Originaux gardes en *_avant_dos.npz. Sans photo de profil, rien ne change."""
import sys, os, json, shutil, subprocess, numpy as np, cv2
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, reperes, F
from studio_serveur import repere, chemin_photo, dossiers
from crane_forme import PY
REG = dict(lacet_min=40., max_mm=6.0, niveaux=14, largeur_mm=6.5, passes=3, force=.8)      # force : une seule photo de profil decide souvent, sa pose n'est pas parfaite
ARETE = [168, 6, 197, 195, 5, 4]


def arete(V): P = reperes(V, ARETE); s = np.r_[0, np.linalg.norm(np.diff(P, axis=0), axis=1).cumsum()]; t = np.linspace(0, s[-1], REG['niveaux']); return np.stack([np.interp(t, s, P[:, k]) for k in range(3)], 1)


def bord(q, p, u, n, demi):
    """point le plus avance selon u parmi q, dans la bande autour de p"""
    d = q - p; m = abs(d @ n) < demi; return np.percentile(d[m] @ u, 99.5) if m.sum() > 2 else np.nan


def ecarts(X, K, m, b, k):
    """mm dont le contour du nez doit avancer (+) ou reculer, a chaque niveau de l'arete"""
    o, R = repere(X); V = (X - o) @ R; A = arete(V); pr = lambda Y: (proj(Y @ R.T + o, K) - b[:2]) * k; p = pr(A); z = pr(A + [0, 0, .001]) - p; ax = p[-1] - p[0]; ax = ax / np.linalg.norm(ax); u = np.array([-ax[1], ax[0]]); u = u if (z @ u).sum() > 0 else -u; av = z @ u                # px par mm d'avancee
    Nz = np.zeros(5023, bool); Nz[idx('nose')] = True; f = F[Nz[F].all(1)]; q = pr(V); g = np.zeros(m.shape[:2], np.uint8); [cv2.fillConvexPoly(g, t.astype(np.int32), 255) for t in q[f]]; r = lambda a: np.argwhere(a)[:, ::-1].astype(float); qm = r(g > 0); nez = (m[..., 0] > 100); qp = r(nez); h = np.linalg.norm(p[1] - p[0]) * .6; e = np.full(len(p), np.nan)
    for i in range(len(p)):
        a, c = bord(qm, p[i], u, ax, h), bord(qp, p[i], u, ax, h)
        if np.isnan(a + c): continue
        s = (p[i] + u * (c + 5 * k ** 0)).astype(int); s = np.clip(s, 0, [m.shape[1] - 1, m.shape[0] - 1]); libre = m[s[1], s[0], 1] < 110 and m[s[1], s[0], 0] < 110               # au dela du bord : ni peau ni nez, donc un vrai contour
        if libre and av[i] > .5: e[i] = (c - a) / av[i]
    return e


def lisser(dz, z):
    """garde l'avancee la ou le contour est sur (milieu de l'arete) ; racine et pointe : raccord sans marche"""
    n = len(dz); c = np.ones(n); c[:5] = [50, .02, .05, .15, .5]; c[-2:] = [.5, .25]; D = np.diff(np.eye(n), 2, axis=0); h = np.where(np.arange(n - 2) < 6, 3., .3)[:, None]; b = np.r_[dz * np.sqrt(c), -(D @ z)[:6] * np.sqrt(3.) * .6, np.zeros(2 * (n - 2) - 6)]; b[0] = 0
    A = np.r_[np.diag(np.sqrt(c)), D[:6] * np.sqrt(3.), np.zeros((n - 8, n)), D * np.sqrt(1.5)]; return np.linalg.lstsq(A, b, rcond=None)[0]


def champ(V, dz):
    """deplacement vers l'avant (m) : dz par niveau de l'arete, fondu sur les flancs ; yeux et levres tenus"""
    A = arete(V); d = V[:, None] - A[None]; L = REG['largeur_mm'] / 1000; i = np.argmin((d[..., 1:] ** 2).sum(-1), 1); y = A[:, 1][::-1]; z = np.interp(V[:, 1], y, dz[::-1]); bas = np.clip(1 - (A[-1, 1] - V[:, 1]) / .011, 0, 1); haut = np.clip(1 - (V[:, 1] - A[0, 1]) / .008, 0, 1); w = np.exp(-(V[:, 0] - A[i, 0]) ** 2 / (2 * L * L)) * bas * haut * np.clip(1 - (A[i, 2] - V[:, 2] - .010) / .014, 0, 1) * (V[:, 2] > 0 * V[:, 2] + A[:, 2].min() - .025)
    for c in ('left_eyeball', 'right_eyeball'): g = idx(c); w *= np.clip((np.linalg.norm(V - V[g].mean(0), axis=1) - .016) / .006, 0, 1)
    w[idx('lips')] = 0; return w * z


if __name__ == '__main__':
    raw, R_ = Path(sys.argv[1]), Path(sys.argv[2]); REG.update(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); rg = json.load(open(R_ / 'reglages.json', encoding='utf-8')) if (R_ / 'reglages.json').exists() else dossiers(R_.name)[3]; vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; av = lambda v, n: raw / v / f'{n}_avant_dos.npz'; prof, ta, bo = [], [], {}
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            if not av(v, n).exists() or 'dos' not in np.load(raw / v / f'{n}.npz').files: shutil.copy2(raw / v / f'{n}.npz', av(v, n))
        d = np.load(av(v, 'cam_tete')); X = d['Xc'].astype(np.float64); R = repere(X)[1]; vz = -X.mean(0) / np.linalg.norm(X.mean(0)) @ R; lac = abs(np.degrees(np.arctan2(vz[0], vz[2])))
        if lac < REG['lacet_min']: continue
        ph = str(chemin_photo(rg, v, R_.name)); H, W = cv2.imread(ph).shape[:2]; f = proj(X, d['K'].astype(np.float64))[idx('face')]; n = max(np.ptp(f, 0)); cx, cy = f.mean(0); bo[v] = [int(max(0, cx - n)), int(max(0, cy - n)), int(min(W, cx + n)), int(min(H, cy + n))]; ta.append([ph, *bo[v], str(raw / v / 'nez_masque.png')]); prof.append((v, round(float(lac))))
    if not prof: print('OK dos du nez : aucune photo de profil, forme gardee'); raise SystemExit
    tj = raw / 'masques_nez.json'; tj.write_text(json.dumps(ta), encoding='utf-8'); r = subprocess.run([str(PY), str(T / 'masques_nez.py'), str(tj)], capture_output=True, text=True, env={**os.environ, 'PYTHONUTF8': '1', 'HF_HUB_OFFLINE': '1'})
    if r.returncode: raise SystemExit('masques : ' + r.stderr[-400:])
    M = {v: cv2.imread(str(raw / v / 'nez_masque.png')) for v, _ in prof}; tot = np.zeros(REG['niveaux'])
    def bouge(X, dz): o, R = repere(X); V = (X - o) @ R; return X + champ(V, dz)[:, None] * R[:, 2]
    def mesure(dz): return np.array([ecarts(bouge((d := np.load(av(v, 'cam_tete')))['Xc'].astype(np.float64), dz), d['K'].astype(np.float64), M[v], bo[v], M[v].shape[1] / (bo[v][2] - bo[v][0])) for v, _ in prof])
    e0 = mesure(tot)
    for _ in range(REG['passes']):
        E = mesure(tot); vu = np.isfinite(E).any(0)
        if vu.sum() < 4: print('OK dos du nez : contour illisible, forme gardee'); raise SystemExit
        e = np.nanmedian(E[:, vu], 0); e = np.interp(np.arange(len(tot)), np.nonzero(vu)[0], e); e = np.convolve(np.pad(e, 2, 'edge'), [.1, .2, .4, .2, .1], 'valid'); tot = np.clip(tot + e / 1000, -REG['max_mm'] / 1000, REG['max_mm'] / 1000); tot[0] = 0; tot[1] *= .7
    X_ = np.load(av(fo['principale'], 'cam_tete_repos'))['Xc'].astype(np.float64); o_, R_o = repere(X_); tot = lisser(tot, arete((X_ - o_) @ R_o)[:, 2]) * REG['force']; e1 = mesure(tot); r = lambda E: [[None if np.isnan(x) else round(float(x), 1) for x in l] for l in E]
    if np.nanmean(abs(e1)) >= np.nanmean(abs(e0)): tot[:] = 0
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            c = dict(np.load(av(v, n))); c['Xc'] = bouge(c['Xc'].astype(np.float64), tot).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['dos'] = np.float32(1); np.savez(raw / v / f'{n}.npz', **c)
    rp = dict(profils=prof, avance_mm=(1000 * tot).round(1).tolist(), ecart_moyen_mm=[round(float(np.nanmean(abs(x))), 2) for x in (e0, e1)], avant=r(e0), apres=r(e1)); (raw / 'dos.json').write_text(json.dumps(rp, indent=1)); print('OK dos du nez', json.dumps(rp))

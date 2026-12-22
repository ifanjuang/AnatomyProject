"""Forme de la tete : Pixel3DMM au repos + relief Face Anything (+ corrections en option), posee sur chaque photo. worker.
usage : forme_p3d.py <dossier RAW> <p3d.npz> <fa.npz | reliefs.json | -> <options json>
Ecrit pour chaque vue RAW/<cle>/cam_tete.npz (avec l'expression de la photo) et cam_tete_repos.npz (au repos), et RAW/forme.json (rapport).
fa.npz : relief Face Anything de la photo principale. reliefs.json : [[cle, fa.npz], ...] relief de plusieurs photos, mediane par point.
options : {"relief": 1.0 (dosage Face Anything), "mode": "mediane"|"une" (une = 1re photo de reliefs.json seule), "rejet": 1, "rejet_mm": 0.8,
           "nez": 0|1, "nez_lam": 4e-4, "yeux": 0|1 (paupieres + globes), "yeux_lam": 2e-5, "sortie": dossier (defaut RAW)}"""
import sys, json, shutil, subprocess, tempfile, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from flame_outils import idx, proj, reperes, mp, accroches, pose, caler_sur, poser_photo, similitude, FV, ELI, F
from chemins import CH
RAW, P3, FA = Path(sys.argv[1]), np.load(sys.argv[2]), sys.argv[3]; OPT = {'relief': 1.0, 'nez': 0, 'nez_lam': 4e-4, 'yeux': 0, 'yeux_lam': 2e-5, **json.loads(sys.argv[4])}
cles = [str(c) for c in P3['cles']]; m = cles[0]; Vc = P3['canonical']
cam = lambda n: dict(np.load(RAW / n / 'cam.npz'))
C0 = cam(m); X0 = C0['Xc'].astype(np.float64); K0 = C0['K'].astype(np.float64); L0 = mp(RAW / m)
B = pose(caler_sur(Vc, X0), accroches(X0, K0, L0), L0, K0)[0]       # tete au repos posee sur la photo principale
M0 = similitude(Vc, B)[0]                                            # repere de Vc -> repere de la photo principale
R_ = np.zeros_like(B); rap = {'principale': m, 'vues': cles, 'options': OPT}

def relief_vue(n, fa):
    """relief Face Anything d'une photo (le long de ses rayons), ramene dans le repere de Vc, et masque des points mesures.
    (essaye : mesurer le relief par rapport a la tete avec l'expression de la photo -> pire, sujet 1, 2026-12-17)"""
    C = cam(n); X = C['Xc'].astype(np.float64); K = C['K'].astype(np.float64); L = mp(RAW / n)
    Bn = pose(caler_sur(Vc, X), accroches(X, K, L), L, K)[0]
    with tempfile.TemporaryDirectory(dir=CH['TMP']) as t:
        q = dict(C); q['Xc'] = Bn; q['uv'] = proj(Bn, K); q.pop('vertices', None); np.savez(Path(t) / 'cam.npz', **q); shutil.copy(RAW / n / 'sapiens_raw_0.npz', t)
        r = subprocess.run([sys.executable, '-I', str(Path(__file__).parent / 'calage_fa.py'), t, fa, '1', str(Path(t) / 'o.npz'), 'geo', '1.5', str(Path(t) / 'm.npz')], capture_output=True, text=True)
        if r.returncode: print(f'relief Face Anything impossible ({n}) :', (r.stdout + r.stderr).strip()[-300:]); return None
        return (np.load(Path(t) / 'o.npz')['Xc'].astype(np.float64) - Bn) @ np.linalg.inv(similitude(Vc, Bn)[0]), np.load(Path(t) / 'm.npz')['mesure'], r.stdout.strip()

def normales(V):
    t = V[F]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V)
    for k in range(3): np.add.at(N, F[:, k], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    return N if (N[idx('nose')] * (V[idx('nose')] - V.mean(0))).sum(1).mean() > 0 else -N

def relief_median(rs):
    """mediane par point de la hauteur du relief (le long de la normale de Vc) sur les photos qui mesurent ce point ;
    une photo trop loin de la mediane sur une zone y est ecartee ; puis lissage et yeux d'un bloc comme calage_fa"""
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    if OPT.get('mode') == 'vecteurs':
        # mediane des deplacements entiers (chaque photo le long de ses rayons, lissage et yeux deja faits par calage_fa)
        Rs = np.stack([R for R, _ in rs]); med = np.median(Rs, 0); ecarts = {}; ecartees = []
        fa_ = idx('face'); zones = {z: idx(z) for z in ('forehead', 'nose', 'lips', 'left_eye_region', 'right_eye_region')}
        if OPT.get('rejet', 1) and len(rs) > 2:
            garde = np.ones(Rs.shape[:2], bool)
            for z, v in zones.items():
                d = np.array([np.median(np.linalg.norm(Rs[k, v] - med[v], axis=1)) for k in range(len(rs))]); ecarts[z] = (1000 * d).round(2).tolist()
                for k in np.where(d > max(OPT.get('rejet_mm', .8) / 1000, 2 * np.median(d)))[0]: garde[k, v] = False; ecartees.append([int(k), z])
            Rm = np.where(garde[..., None], Rs, np.nan); med = np.nanmedian(Rm, 0)
            # raccord : la difference due au rejet est lissee pour ne pas creer de marche au bord des zones
            from scipy import sparse
            from scipy.sparse.linalg import spsolve
            e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); n = len(Vc)
            W_ = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)); W_ = W_ + W_.T; Lp = sparse.diags(np.asarray(W_.sum(1)).ravel()) - W_
            d0 = med - np.median(Rs, 0); A_ = (sparse.eye(n) + 3 * Lp).tocsc(); med = np.median(Rs, 0) + np.stack([spsolve(A_, d0[:, j]) for j in range(3)], 1)
        return med, {'ecarts_mm': ecarts, 'ecartees': ecartees}
    N = normales(Vc); H = np.stack([np.where(mk, (R * N).sum(1), np.nan) for R, mk in rs])     # photos x points
    fa_ = np.zeros(len(Vc), bool); fa_[idx('face')] = True
    zones = {z: idx(z) for z in ('forehead', 'nose', 'lips', 'left_eye_region', 'right_eye_region')}
    reste = fa_.copy()
    for v in zones.values(): reste[v] = False
    cx = Vc[idx('nose')][:, 0].mean(); zones['joue_x+'] = np.where(reste & (Vc[:, 0] > cx))[0]; zones['joue_x-'] = np.where(reste & (Vc[:, 0] <= cx))[0]
    med = np.nanmedian(H, 0) if len(rs) > 1 else H[0]; ecarts = {}; ecartees = []
    if OPT.get('rejet', 1) and len(rs) > 2:
        for z, v in zones.items():
            d = np.array([np.nanmedian(np.abs(H[k, v] - med[v])) if np.isfinite(H[k, v]).sum() > 20 else np.nan for k in range(len(rs))])
            ecarts[z] = (1000 * d).round(2).tolist(); seuil = max(OPT.get('rejet_mm', .8) / 1000, 2 * np.nanmedian(d))
            for k in np.where(d > seuil)[0]: H[k, v] = np.nan; ecartees.append([int(k), z])
        med = np.nanmedian(H, 0)
    w = np.isfinite(med).astype(float); med = np.nan_to_num(med)
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); n = len(Vc)
    W_ = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)); W_ = W_ + W_.T; Lp = sparse.diags(np.asarray(W_.sum(1)).ravel()) - W_
    h = spsolve((sparse.diags(w + 2e-3) + 1.5 * Lp).tocsc(), w * med); D = N * np.clip(h, -.025, .025)[:, None]
    for cote in ('left', 'right'):
        ball = idx(f'{cote}_eyeball'); reg = idx(f'{cote}_eye_region'); c_ = Vc[ball].mean(0); ray = np.linalg.norm(Vc[ball] - c_, axis=1).max()
        bloc = np.union1d(ball, reg[np.linalg.norm(Vc[reg] - c_, axis=1) < 1.5 * ray]); D[bloc] = np.median(D[np.setdiff1d(bloc, ball)], 0)
    return D, {'ecarts_mm': ecarts, 'ecartees': ecartees, 'points_mesures': int(w.sum())}

RL = json.load(open(FA, encoding='utf-8')) if FA.endswith('.json') else ([[m, FA]] if FA != '-' else [])
if RL and OPT['relief'] > 0:
    if OPT.get('mode', 'mediane') == 'une' or len(RL) == 1:          # une seule photo : relief le long de ses rayons (comme avant)
        r = relief_vue(*RL[0])
        if r: R_ = OPT['relief'] * r[0] @ M0; rap['relief'] = r[2]; rap['relief_photos'] = [RL[0][0]]
    else:
        rs = [(n, relief_vue(n, f)) for n, f in RL]; rs = [(n, r) for n, r in rs if r]
        if rs:
            D, info = relief_median([r[:2] for _, r in rs]); R_ = OPT['relief'] * D @ M0
            info['ecartees'] = [[rs[k][0], z] for k, z in info['ecartees']]; rap['relief'] = info; rap['relief_photos'] = [n for n, _ in rs]
vues = []
for i, n in enumerate(cles):
    C = cam(n); X = C['Xc'].astype(np.float64); K = C['K'].astype(np.float64); L = mp(RAW / n)
    E, eE = poser_photo(P3['frames'][i], X, K, L); Bi, eB = poser_photo(Vc, X, K, L)
    A = similitude(B, Bi)[0]                                         # repere de la photo principale -> repere de cette photo
    vues.append(dict(n=n, C=C, K=K, L=L, E=E + R_ @ A, B=Bi + R_ @ A, A=A, ecart_px=float(np.median(eE)), iod=float(np.linalg.norm(L[33] - L[263]))))
D = np.zeros_like(B)                                                 # correction au repos, dans le repere de la photo principale
if OPT['nez']:
    NEZ = [i for i in [168, 6, 197, 195, 5, 4, 2, 98, 327, 97, 326, 129, 358] if i in set(ELI.tolist())]
    N0 = B + R_; ctr = reperes(N0, NEZ); W = np.exp(-((N0[:, None] - ctr[None]) ** 2).sum(-1) / (2 * .009 ** 2))
    W[np.concatenate([idx('left_eyeball'), idx('right_eyeball'), idx('lips')])] = 0
    Wp = reperes(W, NEZ)
    def resoudre(vs, lam):
        c = np.zeros((len(NEZ), 3))
        for _ in range(6):
            J, r = [], []
            for v in vs:
                p = reperes(v['E'] + W @ c @ v['A'], NEZ); x, y, z_ = p.T; K = v['K']; iod = v['iod']
                dP = np.zeros((len(NEZ), 2, 3)); dP[:, 0, 0] = K[0, 0] / z_; dP[:, 0, 2] = -K[0, 0] * x / z_ ** 2; dP[:, 1, 1] = K[1, 1] / z_; dP[:, 1, 2] = -K[1, 1] * y / z_ ** 2
                J.append(np.einsum('nk,nij->nikj', Wp, np.einsum('nij,kj->nik', dP, v['A']) / iod).reshape(2 * len(NEZ), -1))
                r.append(((proj(p, K) - v['L'][NEZ]) / iod).reshape(-1))
            J, r = np.concatenate(J), np.concatenate(r); l_ = lam * len(vs) / .001 ** 2
            c = c + np.linalg.solve(J.T @ J + l_ * np.eye(J.shape[1]), -J.T @ r - l_ * c.ravel()).reshape(-1, 3)
        return c
    cT = resoudre(vues, OPT['nez_lam']); D = W @ cT
    rap['nez'] = {'deplacement_max_mm': float(1000 * np.linalg.norm(D, axis=1).max())}
for v in vues: v['E'], v['B'] = v['E'] + D @ v['A'], v['B'] + D @ v['A']
if OPT['yeux']:
    from scipy.optimize import minimize
    def rot(a, b):
        U, _, Vt = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0))); return U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt
    EY = {'A': ([33,246,161,160,159,158,157,173,133,155,154,153,145,144,163,7], 33, 133), 'B': ([362,398,384,385,386,387,388,466,263,249,390,373,374,380,381,382], 362, 263)}
    ids = EY['A'][0] + EY['B'][0]; fa_ = idx('face'); R0 = vues[0]['B']
    for v in vues: v['Ay'] = rot(R0[fa_], v['B'][fa_])
    balls = {c: idx(f'{c}_eyeball') for c in ('left', 'right')}
    Wy = np.exp(-((R0[:, None] - reperes(R0, ids)[None]) ** 2).sum(-1) / (2 * .0035 ** 2))
    for b_ in balls.values(): Wy[b_] = 0
    Wy = Wy / np.maximum(Wy.sum(1, keepdims=True), 1.); Wyp = reperes(Wy, ids)
    c = np.zeros((len(ids), 3))
    for _ in range(8):
        J, r = [], []
        for v in vues:
            p = reperes(v['E'] + Wy @ c @ v['Ay'], ids); K = v['K']; x, y, z_ = p.T
            dP = np.zeros((len(ids), 2, 3)); dP[:, 0, 0] = K[0, 0] / z_; dP[:, 0, 2] = -K[0, 0] * x / z_ ** 2; dP[:, 1, 1] = K[1, 1] / z_; dP[:, 1, 2] = -K[1, 1] * y / z_ ** 2
            J.append(np.einsum('nk,nij->nikj', Wyp, np.einsum('nij,kj->nik', dP, v['Ay']) / v['iod']).reshape(2 * len(ids), -1)); r.append(((proj(p, K) - v['L'][ids]) / v['iod']).reshape(-1))
        J, r = np.concatenate(J), np.concatenate(r); l_ = OPT['yeux_lam'] * len(vues) / .001 ** 2
        c = c + np.linalg.solve(J.T @ J + l_ * np.eye(J.shape[1]), -J.T @ r - l_ * c.ravel()).reshape(-1, 3)
    N0 = R0 + Wy @ c; dec = {}
    for cote, b_ in balls.items():
        Vb = N0[b_]; o = Vb.mean(0); rr = np.median(np.linalg.norm(Vb - o, axis=1)); P = reperes(N0, ids); P = P[np.linalg.norm(P - o, axis=1) < 2 * rr]
        cout = lambda t: 1000 * (np.abs(np.linalg.norm(P - (o + t / 1000), axis=1) - rr - .0007) + 4 * np.maximum(-(np.linalg.norm(P - (o + t / 1000), axis=1) - rr), 0)).mean() + .01 * np.linalg.norm(t)
        dec[cote] = min((minimize(cout, x0, method='Nelder-Mead') for x0 in ([0, 0, 0], [0, -2, 0], [0, 2, 0], [0, 0, 2], [0, 0, -2])), key=lambda q: q.fun).x / 1000
    for v in vues:
        for k in ('E', 'B'):
            v[k] = v[k] + Wy @ c @ v['Ay']
            for cote, b_ in balls.items(): v[k][b_] += dec[cote] @ v['Ay']
    rap['yeux'] = {'paupieres_max_mm': float(1000 * np.linalg.norm(Wy @ c, axis=1).max()), 'globes_mm': {k: (1000 * d_).round(2).tolist() for k, d_ in dec.items()}}
OUT = Path(OPT['sortie']) if OPT.get('sortie') else RAW                # sortie ailleurs : essais sans toucher a la tete en cours
for v in vues:
    (OUT / v['n']).mkdir(parents=True, exist_ok=True)
    for nom, Z in (('cam_tete.npz', v['E']), ('cam_tete_repos.npz', v['B'])):
        q = dict(v['C']); q['Xc'] = Z.astype(v['C']['Xc'].dtype); q['uv'] = proj(Z, v['K']).astype(v['C']['uv'].dtype); q.pop('vertices', None)
        np.savez(OUT / v['n'] / nom, **q)
rap['ecart_reperes_px'] = {v['n']: v['ecart_px'] for v in vues}
(OUT / 'forme.json').write_text(json.dumps(rap, indent=1), encoding='utf-8')
print('forme : ' + OPT.get('moteur', 'Pixel3DMM') + (' + relief' if R_.any() else '') + (' + nez' if OPT['nez'] else '') + (' + yeux' if OPT['yeux'] else '') + ', ecart median aux reperes ' + ', '.join('%.1f px' % v['ecart_px'] for v in vues))

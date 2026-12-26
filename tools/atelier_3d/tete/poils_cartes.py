"""Cartes des poils, pour Unreal, Blender ou un autre outil : sens, densite, longueur. worker.
usage : poils_cartes.py <dossier tete> <cam_tete_repos.npz> [2048]
Ecrit poils/<tete|corps>_sens.png  : rouge = vers la droite de la texture, vert = vers le haut (128 = nul), bleu = 255 ou il y a des poils
      poils/<tete|corps>_densite.png (blanc = le plus dense) et _longueur.png (blanc = 10 mm), et poils/apercu.jpg (fleches).
Meme source que poils.py : la carte suit exactement les poils affiches."""
import sys, json, numpy as np, cv2
from pathlib import Path
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T)); import flame_outils as fo, chemins
from studio_serveur import repere
R = Path(sys.argv[1]); S = int(sys.argv[3]) if len(sys.argv) > 3 else 2048; O = R / 'poils'; O.mkdir(exist_ok=True); A = np.frombuffer((R / 'studio/poils.bin').read_bytes(), np.float32).reshape(-1, 16); unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9); u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8)
if len(sys.argv)>4:
    from poils_reglages import selection
    A=A[selection(A,json.loads(sys.argv[4]))]
    for zone in ('tete','corps'):
        for carte in ('sens','densite','longueur'): (O / f'{zone}_{carte}.png').unlink(missing_ok=True)
X = np.load(sys.argv[2])['Xc'].astype(float); o, R0 = repere(X); D = np.load(chemins.CH['FLAME_ASSETS']); uvt = D['uvs'][D['uv_faces']].astype(float).copy(); uvt[..., 1] = 1 - uvt[..., 1]; M = [('tete', (X - o) @ R0, fo.F, uvt, A[A[:, 13] >= 0])]
if (R / 'corps/corps.npz').exists():
    z = np.load(R / 'corps/corps.npz'); uv = z['uv'].astype(float).copy(); im = cv2.imread(str(R / 'corps/corps_couleur.png'))[..., :3].sum(-1) > 6; h = len(im); lit = lambda q: im[np.clip(q.mean(1)[:, 1] * h, 0, h - 1).astype(int), np.clip(q.mean(1)[:, 0] * h, 0, h - 1).astype(int)].mean(); u2 = uv.copy(); u2[..., 1] = 1 - uv[..., 1]; M.append(('corps', z['V'].astype(float), z['f'], uv if lit(uv) >= lit(u2) else u2, A[A[:, 13] < 0]))
vues = []
for nom, V, F, uv, a in M:
    if not len(a): continue
    P = np.zeros((S, S, 3), np.float32); TU, TV = np.zeros_like(P), np.zeros_like(P); vu = np.zeros((S, S), bool)
    for i in range(len(F)):                                            # position et tangentes de chaque texel
        p = uv[i] * S; x0, y0 = np.maximum(np.floor(p.min(0)).astype(int) - 1, 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 2, S); e1, e2 = p[1] - p[0], p[2] - p[0]; d = e1[0] * e2[1] - e1[1] * e2[0]
        if x1 <= x0 or y1 <= y0 or abs(d) < 1e-9: continue
        gx, gy = np.arange(x0, x1) + .5 - p[0, 0], (np.arange(y0, y1) + .5 - p[0, 1])[:, None]; b, c = (gx * e2[1] - gy * e2[0]) / d, (e1[0] * gy - e1[1] * gx) / d; m = (b > -.02) & (c > -.02) & (b + c < 1.02); t = V[F[i]]; E1, E2 = t[1] - t[0], t[2] - t[0]
        P[y0:y1, x0:x1][m] = np.stack([1 - b - c, b, c], -1)[m] @ t; TU[y0:y1, x0:x1][m] = unit((E1 * e2[1] - E2 * e1[1]) / d); TV[y0:y1, x0:x1][m] = unit((-E1 * e2[0] + E2 * e1[0]) / d); vu[y0:y1, x0:x1][m] = True
    ii = np.nonzero(vu.ravel())[0]; q = P.reshape(-1, 3)[ii]; k = min(12,len(a)); di, j = cKDTree(a[:, :3]).query(q, k=list(range(1,k+1)), workers=-1); w = np.exp(-(di / .004) ** 2) + 1e-9; w /= w.sum(1, keepdims=True); s = unit((a[j, 6:9] * w[..., None]).sum(1)); indice = min(3,k-1); pres = np.clip((.009 - di[:, indice]) / .004, 0, 1); dens = np.clip(((indice+1) / np.pi) / np.maximum(di[:, indice] * 100, .05) ** 2 / 32, 0, 1) * pres; lon = (a[j, 9] * w).sum(1) / 10 * pres
    tu, tv = TU.reshape(-1, 3)[ii], TV.reshape(-1, 3)[ii]; g = np.stack([(s * tu).sum(1), -(s * tv).sum(1)], 1); g = unit(g)
    def carte(v, vide): r = np.full((S * S, v.shape[1]), vide, np.float32); r[ii] = v; return r.reshape(S, S, -1)
    G = carte(np.concatenate([g * .5 * pres[:, None] + .5, pres[:, None]], 1), .5); G[..., 2][~vu] = 0; DE = cv2.GaussianBlur(carte(dens[:, None], 0)[..., 0], (0, 0), S / 700); LO = carte(lon[:, None], 0)[..., 0]
    cv2.imwrite(str(O / f'{nom}_sens.png'), u8(G)[..., ::-1]); cv2.imwrite(str(O / f'{nom}_densite.png'), u8(DE)); cv2.imwrite(str(O / f'{nom}_longueur.png'), u8(LO))
    n = 1000; hsv = np.zeros((S, S, 3), np.uint8); an = np.degrees(np.arctan2(G[..., 1] - .5, G[..., 0] - .5)) % 360; hsv[..., 0] = an / 2; hsv[..., 1] = 150; hsv[..., 2] = 45 + 190 * G[..., 2] * vu; v = cv2.resize(cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR), (n, n), interpolation=cv2.INTER_AREA); pas = 26
    for y in range(pas // 2, n, pas):
        for x in range(pas // 2, n, pas):
            c = G[y * S // n, x * S // n]
            if c[2] > .5: e = (c[:2] - .5) * 2 * 10; cv2.arrowedLine(v, (int(x - e[0]), int(y + e[1])), (int(x + e[0]), int(y - e[1])), (255, 255, 255), 1, cv2.LINE_AA, tipLength=.4)
    vues.append(v); print('OK cartes', nom, S, 'peau avec poils %.0f %%' % (100 * (pres > .5).mean()))
if vues: cv2.imwrite(str(O / 'apercu.jpg'), np.concatenate(vues, 1), [1, 92])
else: (O / 'apercu.jpg').unlink(missing_ok=True)

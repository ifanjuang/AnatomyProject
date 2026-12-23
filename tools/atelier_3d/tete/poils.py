"""Vrais poils fins, zone par zone, couleur prise sur les cheveux (sinon les sourcils). worker.
usage : poils.py <dossier tete> <cam_tete_repos.npz>  -> studio/poils.bin (float32, 16 par poil) et studio/poils.json
Par poil : racine xyz, normale xyz, sens xyz, longueur (mm), epaisseur (microns), hasard, groupe (0 visage, 1 bras, 2 jambes, 3 cou et epaules), triangle de la tete (-1 : corps), 2 coordonnees barycentriques.
Densites, longueurs et epaisseurs : ordres de grandeur plausibles par zone (corps_zones.npz), pas mesurees sur la personne. Peau visible seulement : rien sous la sous-couche."""
import sys, json, numpy as np, cv2
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import flame_outils as fo, chemins
from studio_serveur import repere
R, cam = Path(sys.argv[1]), sys.argv[2]; T = Path(__file__).parent; rng = np.random.default_rng(7); unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9); PAR_CM2 = 16.
def normales(V, F): t = V[F]; f = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V); [np.add.at(N, F[:, k], f) for k in range(3)]; N = unit(N); return N * np.sign((N * (V - V.mean(0))).sum(1).mean())
def seme(V, F, dens):                                                  # tirage au hasard, proportionnel a la surface et a la densite
    t = V[F]; cm2 = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2 * 1e4; q = cm2 * dens[F].mean(1) * PAR_CM2; n = rng.poisson(q); i = np.repeat(np.arange(len(F)), n); a, b = rng.random((2, len(i))); s = a + b > 1; a[s], b[s] = 1 - a[s], 1 - b[s]; return i, np.stack([1 - a - b, a, b], 1)
def range_(P, N, S, lon, ep, gr, tri, w): return np.concatenate([P, N, S, lon[:, None] * rng.uniform(.55, 1.25, (len(P), 1)), ep[:, None] * rng.uniform(.75, 1.2, (len(P), 1)), rng.random((len(P), 1)), gr[:, None], tri[:, None], w[:, 1:]], 1).astype(np.float32)
X = np.load(cam)['Xc'].astype(float); o, R0 = repere(X); H = (X - o) @ R0; L = []
# visage : duvet court, plus dense sur les joues, la levre du haut et devant les oreilles ; rien sur les levres, les yeux, le bout du nez, le crane
d = np.zeros(len(H)); f = fo.idx('face'); d[f] = 1.6; c = lambda k: H[fo.idx(k)].mean(0); [d.__setitem__(fo.idx(k), 0) for k in ('lips', 'left_eyeball', 'right_eyeball', 'eye_region', 'nose')]; d[fo.idx('forehead')] = .9; nk = fo.idx('neck'); y0 = H[f, 1].min(); d[nk] = np.where(H[nk, 1] > y0 - .05, .7, 0); li = c('lips'); mous = np.exp(-(np.linalg.norm((H - li - [0, .013, 0]) / [.024, .008, .02], axis=1)) ** 2); d = np.maximum(d, 2. * mous * (d > 0))
NH = normales(H, fo.F); i, w = seme(H, fo.F, d); P, N = (H[fo.F[i]] * w[..., None]).sum(1), unit((NH[fo.F[i]] * w[..., None]).sum(1)); front = P[:, 1] > c('nose')[1] + .035; S = np.stack([np.sign(P[:, 0]) * np.where(front, .9, .55), np.where(front, .25, -1.), np.full(len(P), -.35)], 1); L.append(range_(P, N, unit(S - N * (S * N).sum(1, keepdims=True)), np.where(front, 1.1, 1.7), np.full(len(P), 17.), np.zeros(len(P)), i.astype(float), w)); nv = len(P)
cz, cc = T / 'corps_zones.npz', R / 'corps'
if (cc / 'corps.npz').exists():
    z = np.load(cc / 'corps.npz'); V, F, uv = z['V'].astype(float), z['f'], z['uv']; Z = np.load(cz); NV = normales(V, F); s = unit(V[Z['voisin']] - V)
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); g = Z['gr']
    for _ in range(6): a = s.copy(); m = g[E[:, 0]] == g[E[:, 1]]; np.add.at(a, E[m, 0], s[E[m, 1]]); np.add.at(a, E[m, 1], s[E[m, 0]]); s = unit(a)      # sens du poil lisse
    i, w = seme(V, F, Z['dens']); B = lambda q: (q[F[i]] * (w[..., None] if q.ndim == 2 else w)).sum(1); P, N = B(V), unit(B(NV)); S = B(s) + .25 * rng.normal(0, 1, (len(P), 3)); S = unit(S - N * (S * N).sum(1, keepdims=True)); im = cv2.imread(str(cc / ('corps_couleur_base.png' if (cc / 'corps_couleur_base.png').exists() else 'corps_couleur.png')))[..., :3]; h = im.shape[0]; q = (uv[i] * w[..., None]).sum(1); lit = lambda v: im[np.clip(v * h, 0, h - 1).astype(int), np.clip(q[:, 0] * h, 0, h - 1).astype(int)].astype(float); k0, k1 = lit(q[:, 1]), lit(1 - q[:, 1]); k = k0 if (k0.sum(1) > 6).mean() >= (k1.sum(1) > 6).mean() else k1; ok = (k[:, 2] / 255) ** 2.2 / np.maximum((k[:, 0] / 255) ** 2.2, 1e-3) > 1.3
    L.append(range_(P, N, S, B(Z['lon']), B(Z['ep']), g[F[i]].max(1).astype(float), np.full(len(P), -1.), w)[ok])
A = np.concatenate(L); A = A[rng.permutation(len(A))]; mj = R / 'cheveux' / 'meches.json'
if mj.exists(): coul, src = json.loads(mj.read_text())['couleur'], 'cheveux'
else:                                                                  # sans meches : les sourcils, le poil le plus proche qu'on voie
    a = cv2.imread(str(R / 'textures/albedo.png'))[..., 2::-1].astype(float) / 255; D = np.load(chemins.CH['FLAME_ASSETS']); hh, ww = a.shape[:2]; yx = fo.reperes(H, [i for i in (70, 63, 105, 66, 107, 336, 296, 334, 293, 300) if i in fo.ROW]); from scipy.spatial import cKDTree; j = cKDTree(H).query(yx, k=8)[1].ravel(); m = np.isin(fo.F, j); u = D['uvs'][D['uv_faces'][m]]; v = a[np.clip((1 - u[:, 1]) * hh, 0, hh - 1).astype(int), np.clip(u[:, 0] * ww, 0, ww - 1).astype(int)]; v = v[v.sum(1) > .05]; coul, src = (v[np.argsort(v.sum(1))[:max(3, len(v) // 25)]].mean(0) ** 2.2).tolist(), 'sourcils'
O = R / 'studio'; O.mkdir(exist_ok=True); (O / 'poils.bin').write_bytes(A.tobytes()); (O / 'poils.json').write_text(json.dumps(dict(n=len(A), couleur=[float(x) for x in coul], source=src))); print('OK poils', len(A), 'dont visage', nv, 'couleur', np.round(coul, 3), src)

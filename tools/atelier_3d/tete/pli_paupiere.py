"""Pli de la paupiere du haut : trouve sur la photo principale (ligne sombre au-dessus de l'oeil), porte sur la tete, grave dans la normal map. worker.
usage : pli_paupiere.py <RAW> <photo> <dossier textures> [reglages json]   -> textures/normal.png (l'original reste dans RAW/normal_sans_pli.png), RAW/pli.json, RAW/pli.jpg
Position mesuree sur la photo ; profondeur plausible (reglage visuel). Pli peu visible : relief reduit d'autant."""
import sys, json, shutil, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import F, mp, idx
from studio_serveur import repere
import chemins
REG = dict(creux_mm=.45, bourrelet_mm=.55, largeur_mm=.55, etendue_mm=3.2, force=1.0)
HAUT = {'right': [133, 173, 157, 158, 159, 160, 161, 246, 33], 'left': [362, 398, 384, 385, 386, 387, 388, 466, 263]}       # interieur -> exterieur
ANNEAU = {'right': [190, 56, 28, 27, 29, 30, 247], 'left': [414, 286, 258, 257, 259, 260, 467]}
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)


def chercher(G, L, s):
    """chemin le plus sombre entre la paupiere et le sourcil, lisse. Retour : points (n,2) en pixels, confiance 0-1"""
    H = L[HAUT[s]]; D = np.linalg.norm(H[-1] - H[0]); seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(H, axis=0), axis=1))]; t = np.linspace(.08, 1.0, 90); P = np.stack([np.interp(t * seg[-1], seg, H[:, k]) for k in (0, 1)], 1); P = ndi.gaussian_filter1d(P, 4, axis=0, mode='nearest')
    ax = unit(H[-1] - H[0]); no = np.array([ax[1], -ax[0]]); no = no if no[1] < 0 else -no; q = np.linspace(.03, .42, 118); X = P[:, None] + no * (q * D)[None, :, None]
    g = np.log(ndi.map_coordinates(G, [X[..., 1], X[..., 0]], order=1, mode='nearest') + .02); g = ndi.gaussian_filter(g, (2.5, 0)); fin, lar = ndi.gaussian_filter1d(g, 2.2, axis=1), ndi.gaussian_filter1d(g, 9, axis=1); v = np.maximum(lar - fin, 0)          # sillon : plus sombre que ses deux cotes
    A = L[ANNEAU[s]]; ta, qa = (A - H[0]) @ ax / D, np.array([(a - P[np.argmin(np.abs((P - a) @ ax))]) @ no / D for a in A]); o = np.argsort(ta); pr = np.interp((P - H[0]) @ ax / D, ta[o], qa[o]); pr = np.clip(pr, .09, .3)
    cout = -v / .12 + ((q[None] - pr[:, None]) / .07) ** 2 * .35 + 3. * np.clip((.07 - q[None]) / .04, 0, None)      # rappel vers l'anneau du detecteur ; la racine des cils est exclue
    n, m = cout.shape; S = cout.copy(); B = np.zeros((n, m), int); pas = np.arange(-3, 4)
    for i in range(1, n):
        c = np.stack([np.where((np.arange(m) + p >= 0) & (np.arange(m) + p < m), S[i - 1][np.clip(np.arange(m) + p, 0, m - 1)], 1e9) + .12 * p * p for p in pas]); k = c.argmin(0); S[i] += c.min(0); B[i] = np.clip(np.arange(m) + pas[k], 0, m - 1)
    j = [int(S[-1].argmin())]
    for i in range(n - 1, 0, -1): j.append(int(B[i][j[-1]]))
    j = np.array(j[::-1]); cv = v[np.arange(n), j]; qs = ndi.gaussian_filter1d(q[j], 4, mode='nearest'); return P + no * (qs * D)[:, None], float(np.clip(np.median(cv[8:-12]) / .05, 0, 1)), D


def rasterise(S):
    A = np.load(chemins.CH['FLAME_ASSETS']); f = A['faces'].astype(int); uv = A['uvs'][A['uv_faces']].astype(np.float64); fid = np.full((S, S), -1); bar = np.zeros((S, S, 3)); z = np.zeros(5023, bool); z[idx('eye_region')] = True; z[idx('face')] = True
    for s in ('left', 'right'): z[idx(f'{s}_eyeball')] = False
    for i in np.where(z[f].all(1))[0]:
        p = np.stack([uv[i, :, 0] * S - .5, (1 - uv[i, :, 1]) * S - .5], 1); lo, hi = np.maximum(np.floor(p.min(0)).astype(int), 0), np.minimum(np.ceil(p.max(0)).astype(int) + 1, S); e1, e2 = p[1] - p[0], p[2] - p[0]; d = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(d) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(lo[0], hi[0]) - p[0, 0], np.arange(lo[1], hi[1]) - p[0, 1]); u, w = (gx * e2[1] - gy * e2[0]) / d, (e1[0] * gy - e1[1] * gx) / d; m = (u >= -.02) & (w >= -.02) & (u + w <= 1.02)
        fid[lo[1]:hi[1], lo[0]:hi[0]][m] = i; bar[lo[1]:hi[1], lo[0]:hi[0]][m] = np.stack([1 - u - w, u, w], -1)[m]
    return f, uv, fid, bar


if __name__ == '__main__':
    raw, tx = Path(sys.argv[1]), Path(sys.argv[3]); R = {**REG, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}; pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; L = mp(raw / pr); im = np.asarray(ImageOps.exif_transpose(Image.open(sys.argv[2])).convert('RGB')); G = (im.astype(np.float64) / 255).mean(-1) ** 2.2
    C = np.load(raw / pr / 'cam_tete_repos.npz'); X, K = C['Xc'].astype(np.float64), C['K'].astype(np.float64); src = raw / 'normal_sans_pli.png'
    if not src.exists() or '--neuf' in sys.argv: shutil.copy2(tx / 'normal.png', src)
    nm = np.asarray(Image.open(src).convert('RGB')).astype(np.float64) / 255 * 2 - 1; S = nm.shape[0]; f, uv, fid, bar = rasterise(S); ok = fid >= 0; fi, ba = fid[ok], bar[ok]
    P = (ba[..., None] * X[f[fi]]).sum(1); t_ = X[f]; fn = np.cross(t_[:, 1] - t_[:, 0], t_[:, 2] - t_[:, 0]); fn *= np.sign((unit(fn) * unit(t_.mean(1) - X.mean(0))).sum(1).mean()); e1, e2 = t_[:, 1] - t_[:, 0], t_[:, 2] - t_[:, 0]; d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    Tf, Bf = unit((e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]), unit((e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None]); VN = np.zeros_like(X); [np.add.at(VN, f[:, k], fn) for k in range(3)]; N = unit((ba[..., None] * unit(VN)[f[fi]]).sum(1)); Tn = Tf[fi]; Tn = unit(Tn - N * (Tn * N).sum(1, keepdims=True)); Bn = np.cross(N, Tn); Bn *= np.sign((Bn * Bf[fi]).sum(1, keepdims=True))
    p = P @ K.T; p2 = p[:, :2] / p[:, 2:]; dT = np.zeros((len(P), 2)); rap = {}; vis = im.copy(); front = (N * unit(-P)).sum(1) > .15
    for s in HAUT:
        c, conf, D = chercher(G, L, s); cv2.polylines(vis, [np.round(c).astype(np.int32)], False, (0, 255, 80), max(1, int(D / 90)), cv2.LINE_AA); rap[s] = dict(confiance=round(conf, 2), hauteur_pct=round(float(100 * np.median(np.min(np.linalg.norm(c[:, None] - L[HAUT[s]][None], axis=-1), 1)) / D), 1))
        mm = float(np.median(P[np.linalg.norm(p2 - c[45], axis=1) < .3 * D, 2]) / K[0, 0] * 1000) if (np.linalg.norm(p2 - c[45], axis=1) < .3 * D).any() else None      # mm par pixel a cette distance
        if not mm or conf < .1: continue
        z = np.where(front & (np.linalg.norm(p2 - c.mean(0), axis=1) < D))[0]; dd = np.linalg.norm(p2[z, None] - c[None], axis=-1); k = dd.argmin(1); tg = np.gradient(c, axis=0); tg = unit(tg); no = np.stack([tg[:, 1], -tg[:, 0]], 1); no *= np.where(no[:, 1:2] < 0, 1, -1); d = ((p2[z] - c[k]) * no[k]).sum(1) * mm; bo = np.clip(np.minimum(k / 14, (len(c) - 1 - k) / 16), 0, 1); bo = bo * bo * (3 - 2 * bo); prox = np.clip(1.2 - np.abs(dd.min(1) * mm - np.abs(d)) / .8, 0, 1)
        l, e = R['largeur_mm'], R['etendue_mm']; dh = R['creux_mm'] * 2 * d / l ** 2 * np.exp(-(d / l) ** 2) + np.where(d > 0, R['bourrelet_mm'] * (np.exp(-d / (.35 * e)) / (.35 * e) - np.exp(-d / e) / e) * np.clip(d / (.6 * l), 0, 1), .12 * np.exp(d / 1.6) * np.clip(-d / l, 0, 1))      # derivee de la hauteur : creux, bourrelet au-dessus, paupiere legerement bombee dessous
        g3 = unit(np.linalg.inv(K) @ np.c_[c[k] + no[k] * 5, np.ones(len(k))].T - np.linalg.inv(K) @ np.c_[c[k], np.ones(len(k))].T if False else ((np.linalg.inv(K) @ np.c_[no[k], np.zeros(len(k))].T).T)); g3 = unit(g3 - N[z] * (g3 * N[z]).sum(1, keepdims=True)); a = -np.clip(dh, -1.3, 1.3) * bo * prox * R['force'] * (.35 + .65 * conf); dT[z] += np.stack([(g3 * Tn[z]).sum(1), (g3 * Bn[z]).sum(1)], 1) * a[:, None]
    out = nm.copy(); v = out[ok]; v[:, :2] = v[:, :2] / np.maximum(v[:, 2:], .2) + dT; v[:, 2] = 1; touche = np.abs(dT).sum(1) > 1e-4; w = out[ok]; w[touche] = unit(v[touche]); out[ok] = w
    Image.fromarray(((out * .5 + .5) * 255).round().clip(0, 255).astype(np.uint8)).save(tx / 'normal.png'); (raw / 'pli.json').write_text(json.dumps(rap, indent=1)); q = L[[*HAUT['right'], *HAUT['left']]]; a, b = q.min(0).astype(int), q.max(0).astype(int); m = int(.25 * (b - a)[0]); Image.fromarray(vis[max(a[1] - m, 0):b[1] + m, max(a[0] - m // 2, 0):b[0] + m // 2]).save(raw / 'pli.jpg', quality=93); print('OK pli de paupiere', json.dumps(rap), 'texels', int(touche.sum()), 'carte', S)

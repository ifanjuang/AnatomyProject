"""Pli de l'aile du nez : l'ombre et le reflet de la photo, peints a cote du vrai relief (croissant clair, bande grise), sont retires de la couleur ; le relief fait l'ombre. worker.
usage : nez_peau.py <RAW> <albedo.png> <sortie.png> [reglages json]      Narine (sombre) et pores gardes.
Le meme faux bord est aplani dans normal.png, a cote de la sortie."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T))
REG = dict(plein_mm=5.5, bord_mm=10.0, force=.9, grain_mm=.45)


def aplanir(nm, w, sigma):
    """carte de relief : le faux bord (moyennes et grandes formes) revient a plat dans la zone w, les pores restent"""
    S = nm.shape[0]; w = cv2.resize(w.astype(np.float32), (S, S), interpolation=cv2.INTER_LINEAR)[..., None]; n = nm.astype(np.float32) / 127.5 - 1; fin = n - cv2.GaussianBlur(n, (0, 0), sigma); c = np.float32([0, 0, 1]) + fin; n = n * (1 - w) + c * w; n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6); return ((n + 1) * 127.5).round().clip(0, 255).astype(np.uint8)


def retirer(im, P, ok, traits, R):
    """im (S, S, 3) 0..255 ; P position des texels en mm ; traits : lignes brisees le long du pli de chaque aile"""
    S = im.shape[0]; g = np.gradient(P, axis=1); pas = np.linalg.norm(g, axis=-1); prox = np.zeros((S, S), bool); d = np.full((S, S), 1e3)
    for tr in traits:
        for a, b in zip(tr[:-1], tr[1:]): u = b - a; t = np.clip(((P - a) @ u) / (u @ u), 0, 1); d = np.minimum(d, np.linalg.norm(P - a - t[..., None] * u, axis=-1))
    d[~ok] = 1e3; prox = d < R['bord_mm']
    if not prox.any(): return im, 0., np.zeros((S, S))
    k = 1 / np.median(pas[prox & (pas > 0)]); L = np.log((im / 255.) ** 2.2 + .004); Y = L.mean(-1); ref = np.median(Y[(d < 25) & ok]); w = np.clip((R['bord_mm'] - d) / (R['bord_mm'] - R['plein_mm']), 0, 1); w = w * w * (3 - 2 * w)
    pres = np.zeros((S, S), bool)
    for tr in traits: pres |= (np.linalg.norm(P - tr[0], axis=-1) < 9) & (np.linalg.norm(P - tr[1], axis=-1) > 5.5)      # une narine est pres du bas de l'aile, pas au fond du pli
    gb = lambda a, s: ndi.gaussian_filter(a, s); narine = ndi.binary_dilation(ndi.binary_opening(ok & (Y < ref - .95) & (d < 12) & pres, iterations=max(1, int(.3 * k))), iterations=int(1.3 * k)); w = w * (1 - np.clip(gb(narine.astype(float), .5 * k) * 1.6, 0, 1))
    v = ok & (im.sum(2) > 6) & ~narine; bas = np.dstack([gb(L[..., c] * v, R['grain_mm'] * k) for c in range(3)]) / np.maximum(gb(v.astype(float), R['grain_mm'] * k), 1e-3)[..., None]
    q = v * (1 - w) ** 2 * (d < 30) + 1e-6 * v; fill = np.dstack([gb(L[..., c] * q, 4.5 * k) for c in range(3)]) / np.maximum(gb(q, 4.5 * k), 1e-12)[..., None]
    e = (R['force'] * w * v)[..., None] * (fill - bas); o = np.clip(np.exp(L + e) - .004, 0, 1) ** (1 / 2.2) * 255; o[~v] = im[~v]; return o, float(np.abs(e[(w > .5) & v]).mean()), w


if __name__ == '__main__':
    from flame_outils import reperes
    from pli_paupiere import rasterise
    from studio_serveur import repere
    Image.MAX_IMAGE_PIXELS = None; R = {**REG, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}; raw = Path(sys.argv[1]); im = np.asarray(Image.open(sys.argv[2]).convert('RGB'), np.float32); S = im.shape[0]
    pr = json.load(open(raw / 'forme.json', encoding='utf-8'))['principale']; X = np.load(raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0 * 1000
    f, _, fid, bar = rasterise(1024); ok = fid >= 0; P = np.zeros((1024, 1024, 3)); P[ok] = np.einsum('nk,nkd->nd', bar[ok], V[f[fid[ok]]]); L = dict(zip((98, 129, 327, 358, 197), reperes(V, [98, 129, 327, 358, 197]))); haut = lambda a: a + (L[197] - a) * .42 + [0, 0, -2.]
    tr = [np.array([L[98], L[129], haut(L[129])]), np.array([L[327], L[358], haut(L[358])])]; r = 1024 if S <= 1024 else 2048; P = cv2.resize(P, (r, r)) if r != 1024 else P; okr = cv2.resize(ok.astype(np.uint8), (r, r), interpolation=cv2.INTER_NEAREST) > 0
    p = im if S == r else cv2.resize(im, (r, r), interpolation=cv2.INTER_AREA if S > r else cv2.INTER_LINEAR); o, e, w = retirer(p, P, okr, tr, R)
    nf = Path(sys.argv[3]).with_name('normal.png')
    if nf.exists(): nm = np.asarray(Image.open(nf).convert('RGB')); Image.fromarray(aplanir(nm, w, .3 * nm.shape[0] / 1024 * 3)).save(nf)      # le relief peint par la photo, meme zone
    if S != r: g = cv2.resize(np.log((o + 4) / (p + 4)), (S, S), interpolation=cv2.INTER_LINEAR); o = np.clip((im + 4) * np.exp(g) - 4, 0, 255); o[im.sum(2) <= 6] = im[im.sum(2) <= 6]
    Image.fromarray(o.round().clip(0, 255).astype(np.uint8)).save(sys.argv[3]); print(f'OK pli du nez : correction moyenne {100 * e:.0f} %')

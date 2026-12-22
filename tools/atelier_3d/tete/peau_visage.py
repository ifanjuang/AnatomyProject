"""Peau du visage : lumiere coloree des photos retiree (grandes taches, moitie sombre), meches fines sur les joues effacees. worker.
usage : peau_visage.py <RAW> <albedo.png> <sortie.png> [reglages json]
La couleur moyenne ne change que si elle sort de la plage d'une peau (photo tres chaude) ; les details restent ; ce qui est pareil des deux cotes (joues roses) est garde."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T))
from peau_yeux import Zone, combler
REG = dict(symetrie=.85, teinte=.8, clarte=.25, meches=True, saturation_max=22., reste=.25)


def zones(raw, S):
    """levres et yeux (jamais touches), position des texels"""
    from flame_outils import idx, F
    from pli_paupiere import rasterise
    f, _, fid, bar = rasterise(1024); v = np.zeros(5023); v[idx('lips')] = 1; m = np.zeros((1024, 1024), np.float32); ok = fid >= 0; m[ok] = (bar[ok] * v[f[fid[ok]]]).sum(1)
    return Zone(raw, S), cv2.resize(ndi.gaussian_filter(ndi.binary_dilation(m > .3, iterations=6).astype(np.float32), 4), (S, S))


def harmoniser(im, Z, lev, R):
    S = Z.S; q = S // 256; L = np.log((im / 255.) ** 2.2 + .004); red = lambda a: cv2.resize(a.astype(np.float32), (256, 256), interpolation=cv2.INTER_AREA); vu = Z.ok & (im.sum(2) > 30); libre = vu & (lev < .05) & (Z.d > 5) & ~((Z.b > 8) & (Z.b < 30) & (np.abs(Z.a) < 40) & (Z.d < 26))      # ni levres, ni yeux, ni sourcils
    w = red(libre); l = np.dstack([red(L[..., c] * libre) for c in range(3)]); n = lambda a, s: np.dstack([ndi.gaussian_filter(a[..., c], s) for c in range(3)]) / np.maximum(ndi.gaussian_filter(w, s), 1e-4)[..., None]; B = n(l, 7); large = n(l, 16); t = np.clip(ndi.gaussian_filter(w, 7) / .25, 0, 1)[..., None]; B = B * t + large * (1 - t); fin = n(l, 3); tf = np.clip(ndi.gaussian_filter(w, 3) / .4, 0, 1)[..., None]; fin = fin * tf + B * (1 - tf); B = B.mean(-1, keepdims=True) + fin - fin.mean(-1, keepdims=True)      # teinte : taches plus petites que pour la clarte
    P = cv2.resize(Z.P, (256, 256), interpolation=cv2.INTER_NEAREST); ok = cv2.resize(vu.astype(np.uint8), (256, 256), interpolation=cv2.INTER_NEAREST) > 0; A = P[ok]; j = cKDTree(A).query(A * [-1, 1, 1])[1]; b = B[ok]; mir = b[j]; s = b + (.5 * (b + mir) - b) * R['symetrie']          # moyenne des deux cotes
    med = np.median(s, 0); Y, Ym = s.mean(1, keepdims=True), med.mean(); C, Cm = s - Y, med - Ym; cible = Ym + (Y - Ym) * (1 - R['clarte']) + Cm + (C - Cm) * (1 - R['teinte']); g = np.zeros((256, 256, 3), np.float32); g[ok] = cible - b; g[ok] -= np.median(g[ok], 0)
    ix = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True); g = np.dstack([ndi.gaussian_filter(g[..., c][tuple(ix)], 1.5) for c in range(3)]).clip(-.9, .9); g = cv2.resize(g, (S, S), interpolation=cv2.INTER_CUBIC) * (1 - .7 * lev[..., None])
    o = (np.clip(np.exp(L + g) - .004, 0, 1)) ** (1 / 2.2) * 255; plein = im.sum(2) > 6; o[~plein] = im[~plein]; return o, float(np.abs(g[vu]).mean())


def blanc(im, Z, lev, R):
    """photo tres chaude : la peau est trop saturee. Balance des blancs de toute la texture, a clarte egale ; rien si la saturation est normale"""
    lab = lambda a: cv2.cvtColor(np.asarray(a, np.float32).reshape(1, -1, 3) / 255, cv2.COLOR_RGB2LAB)[0]; m = Z.ok & (lev < .05) & (Z.d > 5) & (im.sum(2) > 40); rgb = np.median(im[m], 0); q = lab(rgb)[0]; c = float(np.hypot(q[1], q[2])); M = R['saturation_max']
    if c <= M: return im, c, c
    k = (M + (c - M) * R['reste']) / c; but = cv2.cvtColor(np.float32([[[q[0], q[1] * k, q[2] * k]]]), cv2.COLOR_LAB2RGB)[0, 0] * 255; g = (but / rgb) ** 2.2
    o = np.clip((im / 255.) ** 2.2 * g, 0, 1) ** (1 / 2.2) * 255; o[im.sum(2) <= 6] = im[im.sum(2) <= 6]; return o, c, c * k


def meches(im, Z, lev):
    """traits fins et allonges, clairs ou sombres, sur les joues et les tempes (jamais au centre du visage : grains de beaute, plis)"""
    k, mm = Z.k, Z.mm; Y = np.log(im.mean(-1) + 8); vu = Z.ok & (im.sum(2) > 6); Y = np.where(vu, Y, np.median(Y[vu])); zone = vu & (lev < .02) & (Z.d > 9) & (np.abs(Z.P[..., 0]) > 38) & ~((Z.b > 6) & (Z.b < 32) & (Z.a < 34))
    t = int(4 * mm) | 1; g = ndi.gaussian_filter(Y, .8 * k); tr = np.maximum(ndi.grey_closing(g, t) - g, g - ndi.grey_opening(g, t)); gr = np.median(tr[zone]) if zone.any() else 0; m = zone & (tr > max(.075, 3.2 * gr)); lb, n = ndi.label(ndi.binary_dilation(m, iterations=int(k)))
    if not n: return im, 0.
    bons = np.zeros(n + 1, bool)
    for i, sl in enumerate(ndi.find_objects(lb), 1):
        r, c = np.nonzero(lb[sl] == i)
        if len(r) < 25 * k * k: continue
        e = np.linalg.eigvalsh(np.cov(np.stack([r, c]))); bons[i] = 4 * np.sqrt(e[1]) > 4.5 * mm and (e[1] > 4 * e[0] or len(r) > 60 * mm * mm)
    m = ndi.binary_dilation(bons[lb], iterations=int(2 * k)) & vu; o = combler(im, m, vu & ~ndi.binary_dilation(m, iterations=int(2 * k)), k); o[~vu] = im[~vu]; return np.clip(o, 0, 255), float(m.sum() / Z.ok.sum())


if __name__ == '__main__':
    Image.MAX_IMAGE_PIXELS = None; R = {**REG, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}; im = np.asarray(Image.open(sys.argv[2]).convert('RGB'), np.float32); Z, lev = zones(sys.argv[1], im.shape[0]); p = 0.
    if R['meches']: im, p = meches(im, Z, lev)
    o, e = harmoniser(im, Z, lev, R); o, c0, c1 = blanc(o, Z, lev, R); Image.fromarray(o.round().clip(0, 255).astype(np.uint8)).save(sys.argv[3]); print(f'OK peau du visage : meches {100 * p:.1f} %, correction moyenne {100 * e:.0f} %' + (f', saturation {c0:.0f} -> {c1:.0f}' if c1 != c0 else ''))

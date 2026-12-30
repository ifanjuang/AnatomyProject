"""Trois notes de plus pour le banc : relief, contour et sante de la surface. Elles departagent des tetes que les reperes ramenent a la meme moyenne.
usage (worker Sapiens2, -I) : banc_relief.py <photo.png> <sortie.npz> [autre photo, autre sortie...] -> normales et zones de la photo temoin, une seule fois par temoin
relief  : ecart (degres) entre les pentes du rendu et celles que Sapiens2 lit sur la photo, sur la peau. Sapiens2 peut se tromper, mais de la meme facon pour tous.
contour : la ou la peau touche le fond sur la photo, distance au bord du rendu, en % de l'ecart des yeux. None si trop peu de bord visible (cheveux).
sante   : part du visage ou la surface fait une arete vive ou manque, loin des yeux, narines et levres : interieur de la bouche qui traverse, pli, trou. Maillages seulement : la surface granuleuse d'un nuage de splats fait de fausses aretes.
Une tete abimee est signalee a part : une bonne note de relief ne la rattrape pas."""
import sys
import numpy as np

PEAU, FOND, LEVRES = 3, 0, (22, 23, 24, 25, 26)
ARETE, ABIME = 20., 1.                         # une joue ou un front ne tourne pas de plus de 20 degres en quelques millimetres ; % du visage a partir duquel on signale


def photo(*F):
    """photos temoins deja recadrees -> normales (n,n,3) et zones (n,n) ; F : image, sortie, image, sortie... un seul chargement des modeles"""
    import sapiens2_modeles as M
    from PIL import Image
    P = [Image.open(a).convert('RGB') for a in F[::2]]; m = M.charge('normales'); N = [M.normales(m, x) for x in P]; del m; M.liberer(); m = M.charge('seg')
    for x, y, s in zip(P, N, F[1::2]): np.savez_compressed(s, normales=y.astype(np.float16), seg=M.zones(m, x))


def profondeur(T, R, t, K, n):
    """(profondeur, couverture) d'un maillage : triangles (m,3,3) remplis un a un par lots de meme taille, le plus proche gagne"""
    X = T @ R.T + t; X = X[(X[..., 2] > 1e-6).all(1)]; u = X[..., 0] / X[..., 2] * K[0, 0] + K[0, 2]; v = X[..., 1] / X[..., 2] * K[1, 1] + K[1, 2]; w = 1 / X[..., 2]
    x0, y0 = np.floor(u.min(1)).astype(int), np.floor(v.min(1)).astype(int); c = np.maximum(np.ceil(u.max(1)) - x0, np.ceil(v.max(1)) - y0).astype(int) + 1; Z = np.zeros(n * n)
    ok = (x0 < n) & (y0 < n) & (u.max(1) >= 0) & (v.max(1) >= 0); d = (v[:, 1] - v[:, 2]) * (u[:, 0] - u[:, 2]) + (u[:, 2] - u[:, 1]) * (v[:, 0] - v[:, 2]); ok &= abs(d) > 1e-9; taille = 2 ** np.ceil(np.log2(np.maximum(c, 1))).astype(int)
    for k in np.unique(taille[ok]):
        I = np.nonzero(ok & (taille == k))[0]; g = np.stack(np.meshgrid(np.arange(k), np.arange(k)), -1).reshape(-1, 2)
        for i in np.array_split(I, max(1, len(I) * k * k // 4_000_000)):
            a, b = x0[i][:, None] + g[:, 0], y0[i][:, None] + g[:, 1]; p, q = a - u[i, 2][:, None], b - v[i, 2][:, None]
            l0 = ((v[i, 1] - v[i, 2])[:, None] * p + (u[i, 2] - u[i, 1])[:, None] * q) / d[i][:, None]; l1 = ((v[i, 2] - v[i, 0])[:, None] * p + (u[i, 0] - u[i, 2])[:, None] * q) / d[i][:, None]; l2 = 1 - l0 - l1
            m = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6) & (a >= 0) & (b >= 0) & (a < n) & (b < n); W = l0 * w[i, 0][:, None] + l1 * w[i, 1][:, None] + l2 * w[i, 2][:, None]; np.maximum.at(Z, (b * n + a)[m], W[m])
    Z = Z.reshape(n, n); a = (Z > 0).astype(float); return np.where(Z > 0, 1 / np.maximum(Z, 1e-12), 0), a


def lisse(z, m, s):
    """flou qui ignore l'exterieur du masque"""
    import cv2
    w = cv2.GaussianBlur(m.astype(np.float32), (0, 0), s); return cv2.GaussianBlur(np.where(m, z, 0).astype(np.float32), (0, 0), s) / np.maximum(w, 1e-6)


def pentes(z, a, K, s=2.):
    """normales (x droite, y bas, z avant, tournees vers la camera) d'une carte de profondeur"""
    m = (a > .5) & (z > 0); z = lisse(z, m, s); v, u = np.mgrid[:z.shape[0], :z.shape[1]]
    P = np.stack([(u - K[0, 2]) / K[0, 0] * z, (v - K[1, 2]) / K[1, 1] * z, z], -1); N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)); N /= np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-12)
    return N * np.where(N[..., 2:] > 0, -1, 1), m


def coque(L, ids, n, marge=0):
    import cv2
    h = L[list(ids)]; h = h[np.isfinite(h).all(1)]; m = np.zeros((n, n), np.uint8)
    if len(h) > 2: cv2.fillConvexPoly(m, cv2.convexHull(h.astype(np.float32)).astype(np.int32), 1)
    if marge: k = np.ones((2 * abs(marge) + 1,) * 2, np.uint8); m = (cv2.dilate if marge > 0 else cv2.erode)(m, k)
    return m > 0


def relief(z, a, K, Np, seg):
    """(ecart moyen, ecart median) en degres, sur la peau vue des deux cotes, sans le bord du rendu"""
    import cv2
    n = len(z); g = n / 93; N, m = pentes(z, a, K, g); Np = np.stack([cv2.GaussianBlur(np.asarray(Np[..., k], np.float32), (0, 0), g) for k in range(3)], -1)      # meme flou (~3 mm) des deux cotes : on compare la forme, pas le grain des splats
    m = cv2.erode(m.astype(np.uint8), np.ones((n // 64 + 1,) * 2, np.uint8)) > 0
    q = m & (cv2.erode((seg == PEAU).astype(np.uint8), np.ones((n // 100 + 1,) * 2, np.uint8)) > 0)
    if q.sum() < 2000: return None
    e = np.degrees(np.arccos(np.clip((N[q] * Np[q]).sum(1) / np.maximum(np.linalg.norm(Np[q], axis=1), 1e-6), -1, 1))); return round(float(e.mean()), 2), round(float(np.median(e)), 2)


def contour(a, seg, iod, visage):
    """distance moyenne du bord peau/fond de la photo au bord du rendu, en % de l'ecart des yeux"""
    from scipy import ndimage as ndi
    p = np.isin(seg, (PEAU, *LEVRES)); b = p & ~ndi.binary_erosion(p) & ndi.binary_dilation(seg == FOND, iterations=3) & visage; b[[0, -1]] = b[:, [0, -1]] = False
    if b.sum() < .5 * iod or (a[seg == FOND] > .5).mean() > .6: return None      # bord cache par les cheveux, ou decor garde dans le rendu : rien a comparer
    r = a > .5; d = ndi.distance_transform_edt(~(r ^ ndi.binary_erosion(r))); return round(float(np.minimum(100 * d[b] / iod, 25).mean()), 2)


def manque(a, seg, iod):
    """% de la peau visible sur la photo (visage et cou, loin des bords) ou le rendu est vide : joue dechiree, cou absent"""
    from scipy import ndimage as ndi
    p = ndi.distance_transform_edt(np.pad(np.isin(seg, (PEAU, *LEVRES)), 1, mode='edge'))[1:-1, 1:-1] > .12 * iod
    return round(float(100 * (a[p] < .5).mean()), 2) if p.sum() > 500 else None


def sante(z, a, K, L, contour_ids):
    """% du visage ou la surface fait une arete vive ou manque ; L : reperes releves sur ce rendu"""
    n = len(z); iod = np.linalg.norm(np.nanmean(L[[362, 263]], 0) - np.nanmean(L[[33, 133]], 0)); v = coque(L, contour_ids, n, -int(.12 * iod)); g = int(.10 * iod)
    for ids in ((33, 133, 159, 145), (362, 263, 386, 374), (61, 291, 0, 17), (98, 327, 2, 1, 4), (48, 64, 4, 98), (278, 294, 4, 327)): v &= ~coque(L, ids, n, g)
    if v.sum() < 500: return None
    import cv2
    m = a > .5; N, _ = pentes(z, a, K, .012 * iod); M = np.stack([cv2.GaussianBlur((N[..., k] * m).astype(np.float32), (0, 0), .06 * iod) for k in range(3)], -1); M /= np.maximum(np.linalg.norm(M, axis=-1, keepdims=True), 1e-9)
    v &= N[..., 2] < -.35                                              # surface trop de biais : illisible
    return round(float(100 * ((~m) | ((N * M).sum(-1) < np.cos(np.radians(ARETE))))[v].mean()), 2) if v.sum() > 500 else None


if __name__ == '__main__': sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__))); photo(*sys.argv[1:])

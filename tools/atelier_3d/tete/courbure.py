"""Courbure de la surface visible, d'apres les normales : de combien l'orientation change d'un point a son voisin.
Tourner tout le corps ne change pas la courbure. Bombe = positif, creux = negatif. Une seule vue : hypothese d'une projection sans perspective, bords rasants ecartes.
Unite : 1 / taille de la personne (racine de sa surface dans l'image), donc independante du cadrage. Une boule seule vaut environ 1,8 partout."""
import numpy as np
RASANT = .25                                                               # au-dela de 75 degres, la normale vue d'une seule image n'est plus fiable


def taille(masque): return max(float(np.sqrt(np.count_nonzero(masque))), 1.)


def lisse(N, masque, sigma):
    """normales adoucies sans melanger le fond ni les bords rasants ; -> (normales unitaires, poids)"""
    import cv2
    w = (masque & (N[..., 2] < -RASANT) & np.isfinite(N).all(-1)).astype(np.float32); f = lambda x: cv2.GaussianBlur(x, (0, 0), sigma)
    S = f(np.nan_to_num(N).astype(np.float32) * w[..., None]); p = f(w); return S / np.maximum(np.linalg.norm(S, axis=-1, keepdims=True), 1e-6), np.where(w > 0, p, 0)


def courbure(N, masque, finesse=1.2):
    """N : (h, w, 3), x a droite, y en bas, z vers le fond. finesse : rayon d'adoucissement en % de la taille.
    -> (moyenne, plus grande, plus petite) courbures, nan hors de la partie fiable, et les normales adoucies"""
    L = taille(masque); s = max(L * finesse / 100, 1.); n, p = lisse(N, masque, s); nz = np.minimum(n[..., 2], -RASANT / 2)
    zu, zv = -n[..., 0] / nz, -n[..., 1] / nz                              # pente de la surface
    nv, nu = np.gradient(n, axis=(0, 1)); a, b = nu[..., 0] + nu[..., 2] * zu, nu[..., 1] + nu[..., 2] * zv; c, d = nv[..., 0] + nv[..., 2] * zu, nv[..., 1] + nv[..., 2] * zv; m = (b + c) / 2
    E, F, G = 1 + zu ** 2, zu * zv, 1 + zv ** 2; D = E * G - F ** 2
    H = (G * a - 2 * F * m + E * d) / (2 * D); K = (a * d - m ** 2) / D; r = np.sqrt(np.maximum(H ** 2 - K, 0)); bon = (p > .7) & (n[..., 2] < -RASANT)
    return tuple(np.where(bon, x * L, np.nan).astype(np.float32) for x in (H, H + r, H - r)) + (np.where(bon[..., None], n, np.nan).astype(np.float32),)


def borne(C):
    """meme echelle de couleur pour toutes les images d'une video"""
    v = np.concatenate([np.abs(c[np.isfinite(c)])[::7] for c in C]); return max(float(np.percentile(v, 95)), .5) if len(v) else 1.


def couleurs(image, c, lim):
    """bombe orange, creux bleu, plat gris ; gris fonce : hors mesure"""
    g = image.mean(-1, keepdims=True) * .35 + 95; t = np.clip(np.nan_to_num(c) / lim, -1, 1)[..., None]; k = np.where(t > 0, [244., 114., 48.], [37., 125., 224.]); a = np.abs(t) ** .7
    return np.where(np.isfinite(c)[..., None], g * (1 - a) + k * a, image * .25).clip(0, 255).astype(np.uint8)


def ligne(c, seuil=2.):
    """parts nettement bombees et creuses (%), puis mediane, 5e et 95e centiles"""
    v = c[np.isfinite(c)]
    return [round(100 * float((v > seuil).mean()), 1), round(100 * float((v < -seuil).mean()), 1), *(round(float(x), 2) for x in np.percentile(v, [50, 5, 95]))] if len(v) else [''] * 5


def petit(x, cote=512):
    """version reduite pour le fichier brut ; les trous restent des trous"""
    import cv2
    k = min(1., cote / max(x.shape[:2])); return (x if k == 1 else cv2.resize(x, (round(x.shape[1] * k), round(x.shape[0] * k)), interpolation=cv2.INTER_NEAREST)).astype(np.float16)

"""Raccord de la peau du corps a celle du cou, a l'export : memes gains que l'atelier (peauCorps dans studio.html).
Le corps est deja fondu au cou sur quelques centimetres : deux gains, pres du cou et au loin, melanges selon la distance a la tete. La sous-couche grise ne change pas."""
import numpy as np, cv2
from scipy.spatial import cKDTree
PRES, LOIN = .01, .06                                                  # metres


def lisse(d): t = np.clip((d - PRES) / (LOIN - PRES), 0, 1); return t * t * (3 - 2 * t)


def gains(j):
    """valeurs venues de la page : deux triplets bornes, ou None si rien a faire"""
    try: g = np.array([j['pres'], j['loin']], float)
    except (KeyError, TypeError, ValueError): return None
    return np.clip(g, .4, 2.5) if g.shape == (2, 3) and np.isfinite(g).all() and np.abs(g - 1).max() > 1e-3 else None


def applique(rgb, V, F, UV, tete, g, cote=1024):
    """rgb uint8 ; V, F, UV (v vers le bas) : corps ; tete : sommets de la tete, meme repere ; g : gains()"""
    import teint
    w = lisse(cKDTree(tete).query(V)[0]); c = np.full((cote, cote), -1, np.float32); q = np.int32(np.round(UV[F] * cote * 16)); m = w[F].mean(1)
    for t, x in zip(q, m): cv2.fillConvexPoly(c, t, float(x), shift=4)
    from scipy.ndimage import distance_transform_edt
    i = distance_transform_edt(c < 0, return_distances=False, return_indices=True); c = cv2.resize(cv2.GaussianBlur(c[i[0], i[1]], (0, 0), 1.5), rgb.shape[1::-1], interpolation=cv2.INTER_LINEAR); r = rgb.copy()
    for y in range(0, len(rgb), 512):
        x = teint.lin(rgb[y:y + 512, :, :3] / 255.); p = np.clip((x[..., 0] / np.maximum(x[..., 2], 1e-3) - 1.12) / .28, 0, 1)[..., None]; k = c[y:y + 512, :, None]
        r[y:y + 512, :, :3] = np.clip(teint.srgb(x * (1 + p * (g[0] * (1 - k) + g[1] * k - 1))) * 255 + .5, 0, 255).astype(np.uint8)
    return r

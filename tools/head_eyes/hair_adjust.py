"""Réglages non destructifs d'une coiffure en mèches : couleur, épaisseur, frisottis, longueur, segments.

Les mêmes formules peuvent tourner dans un aperçu sur carte graphique : `strand_noise` ne dépend que de
l'indice de la mèche, avec des entiers 32 bits. Longueurs en mètres, y vers le haut, couleurs linéaires."""
import numpy as np

LUMA = np.array([.2126, .7152, .0722])
FRIZZ_M = .006
DEFAULTS = dict(dye=(.19, .07, .02), dye_amount=0., hue_deg=0., saturation=1., stops=0., width=1., frizz=0., length=1., segments=39,
                width_curve=(1, .33, 1, .67, .75, .25), frizz_curve=(0, .33, .2, .67, .6, 1), light_curve=(1, .33, 1, .67, 1, 1))


def bezier(curve, t):
    """Ordonnée, à l'abscisse t (0 racine, 1 pointe), de la courbe (y0, x1, y1, x2, y2, y3)."""
    y0, x1, y1, x2, y2, y3 = curve
    u = np.linspace(0, 1, 257)
    a, b, c, d = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
    return np.interp(t, b * x1 + c * x2 + d, a * y0 + b * y1 + c * y2 + d * y3)


def strand_noise(count, channel):
    """Un nombre dans [0, 1[ par mèche, reproductible hors de numpy."""
    mask = 0xFFFFFFFF
    x = (np.arange(1, count + 1, dtype=np.uint64) * 0x9E3779B1 + channel * 0x85EBCA6B) & mask
    x ^= x >> np.uint64(15)
    x = x * 0x2C1B3CED & mask
    x ^= x >> np.uint64(12)
    x = x * 0x297A2D39 & mask
    x ^= x >> np.uint64(15)
    return x.astype(np.float64) / 2 ** 32


def recolor(colors, t, luma, o):
    lum = (colors @ LUMA)[..., None]
    out = colors + (np.asarray(o['dye']) * lum / max(luma, 1e-4) - colors) * o['dye_amount']
    a = np.radians(o['hue_deg'])
    c, s = np.cos(a), np.sin(a) / np.sqrt(3)
    k = (1 - c) / 3
    out = np.maximum(out @ np.array([[c + k, k + s, k - s], [k - s, c + k, k + s], [k + s, k - s, c + k]]), 0)
    lum = (out @ LUMA)[..., None]
    return np.maximum(lum + (out - lum) * o['saturation'], 0) * 2. ** o['stops'] * bezier(o['light_curve'], t)[None, :, None]


def adjust(points, colors, **options):
    """points, colors (mèches, points, 3) -> points, couleurs, facteur d'épaisseur. Les entrées ne sont pas modifiées."""
    unknown = set(options) - set(DEFAULTS)
    if unknown:
        raise ValueError(f'réglage inconnu : {sorted(unknown)}')
    o = {**DEFAULTS, **options}
    P, C = np.asarray(points, np.float64), np.asarray(colors, np.float64)
    n, m = P.shape[:2]
    t = np.linspace(0, 1, int(o['segments']) + 1)
    total = np.linalg.norm(np.diff(P, axis=1), axis=-1).sum(1)[:, None]
    s = t * o['length']
    u = np.minimum(s, 1) * (m - 1)
    i = np.minimum(u.astype(int), m - 2)
    a = (u - i)[None, :, None]
    Q, K = P[:, i] * (1 - a) + P[:, i + 1] * a, C[:, i] * (1 - a) + C[:, i + 1] * a
    unit = lambda v: v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    tip = unit(unit(P[:, -1] - P[:, -2]) + [0, -1, 0])                    # une mèche rallongée retombe
    Q = Q + (np.maximum(s - 1, 0)[None] * total)[..., None] * tip[:, None]
    if o['frizz']:
        h = [strand_noise(n, k)[:, None] for k in range(4)]
        d = s[None] * total
        amp = o['frizz'] * FRIZZ_M * (.2 + 1.8 * h[3] ** 2) * bezier(o['frizz_curve'], t)[None]
        Q = Q + np.stack([amp * (.7 * np.sin(2 * np.pi * (d / .025 + h[k])) + .3 * np.sin(2 * np.pi * (d / .009 + h[(k + 1) % 3]))) for k in range(3)], -1)
    luma = float(np.median(C.reshape(-1, 3), 0) @ LUMA)
    return Q, recolor(K, t, luma, o), o['width'] * np.maximum(bezier(o['width_curve'], t), .02)[None] * np.ones((n, 1))

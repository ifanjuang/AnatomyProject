"""Visage penche ou tordu en bloc dans sa profondeur : axe du visage et lignes des yeux, du nez, de la bouche, lus sur les reperes de la photo.
Un visage ressemblant n'est pas symetrique : on ne cherche que deux nombres pour toute la tete, jamais un cote copie sur l'autre.
  penche : de combien la profondeur glisse quand on va vers un cote (mm par mm) ;   tordu : la meme chose, mais opposee en haut et en bas (a 5 cm du centre)
Un visage simplement tourne n'est pas penche : son nez et son axe tournent avec lui, c'est ce qui les separe."""
import numpy as np

MILIEU = (10, 151, 9, 8, 168, 6, 197, 195, 5, 4, 1, 2, 0, 17, 18, 200, 199, 175)                                      # front, dos du nez, levres, menton
PAIRES = {'eyes': ((468, 473), (33, 263), (133, 362), (105, 334), (107, 336), (70, 300)), 'nose': ((129, 358), (98, 327), (48, 278), (49, 279), (220, 440), (45, 275)),
          'mouth': ((61, 291), (37, 267), (84, 314), (40, 270), (91, 321)), 'cheeks': ((50, 280), (205, 425), (117, 346), (101, 330)), 'chin': ((83, 313), (182, 406), (194, 418), (204, 424))}
LIGNES = ('eyes', 'nose', 'mouth')
NATUREL = .05                                                             # mesure sur dix tetes et trois moteurs : 0,00 a 0,05, la meme valeur sur trois calculs d'une meme personne
NET = .10; TOUR = 20.; HAUT = .05


def points(z, a, K, px_mm, R):
    """reperes de la photo (pixels) poses sur la surface vue ; non fini : hors de la tete"""
    h, l = z.shape; r = max(1, int(1.5 / px_mm)); Q = np.full((len(R), 3), np.nan)
    for i, (x, y) in enumerate(R):
        if not np.isfinite([x, y]).all(): continue
        c, b = int(round(x)), int(round(y)); w = (slice(b - r, b + r + 1), slice(c - r, c + r + 1))
        if r <= c < l - r and r <= b < h - r and (a[w] > .8).all(): Q[i] = np.array([(x - K[0, 2]) / K[0, 0], (y - K[1, 2]) / K[1, 1], 1.]) * np.median(z[w])
    return Q


def cadre(Q):
    """(u, v, centre) : u suit les lignes des yeux, du nez et de la bouche sur la photo, v descend le long de l'axe"""
    P = [q for k in LIGNES for q in PAIRES[k] if np.isfinite(Q[list(q)]).all()]; d = np.sum([Q[b, :2] - Q[a, :2] for a, b in P], 0); u = d / np.linalg.norm(d); return u, np.array([-u[1], u[0]]), np.mean([(Q[a] + Q[b]) / 2 for a, b in P], 0)


def cherche(U, V, Z, paires, milieu):
    """penche, tordu et plan du milieu qui expliquent ensemble les paires et l'axe ; un repere a part (sourire, nez devie) pese peu"""
    from scipy.optimize import least_squares
    A, B = np.array(paires).T
    def res(p):
        n = np.array([np.cos(p[2]) * np.cos(p[3]), np.sin(p[3]), np.sin(p[2]) * np.cos(p[3])]); Y = np.stack([U, V, Z - p[0] * U - p[1] * U * V / HAUT], 1); D = Y[B] - Y[A]
        return 1000 * np.concatenate([(Y[A] + Y[B]) @ n - 2 * p[4], (D - np.outer(D @ n, n)).ravel(), 2 * (Y[milieu] @ n - p[4])])
    s = least_squares(res, np.zeros(5), loss='soft_l1', f_scale=1.5, x_scale=[.1, .1, .1, .1, .005]); return s.x, float(np.sqrt(np.mean(np.clip(s.fun, -6, 6) ** 2)))


def lit(z, a, K, px_mm, R):
    """ce que disent l'axe et les lignes ; None : trop de reperes caches"""
    if R is None: return None
    Q = points(z, a, K, px_mm, R); bon = {g: [q for q in L if np.isfinite(Q[list(q)]).all()] for g, L in PAIRES.items()}; M = [i for i in MILIEU if np.isfinite(Q[i]).all()]
    if min(len(bon[g]) for g in LIGNES) < 3 or len(M) < 10: return None
    u, v, c = cadre(Q); D = np.nan_to_num(Q - c); U, V, Z = D[:, :2] @ u, D[:, :2] @ v, D[:, 2]; tout = lambda sauf=None: [q for g in bon if g != sauf for q in bon[g]]; p, reste = cherche(U, V, Z, tout(), M)
    J = np.array([cherche(U, V, Z, tout(g), M)[0][:2] for g in LIGNES]); n = np.sin(p[2]) / np.cos(p[2]); L = {g: float(np.median([(Z[b] - Z[a_]) / (U[b] - U[a_]) - n for a_, b in bon[g]])) for g in LIGNES}
    return {'penche': float(p[0]), 'tordu': float(p[1]), 'tour_deg': float(np.degrees(p[2])), 'reste_mm': reste, 'desaccord': float(np.abs(J - p[:2]).max()), 'lignes': L, 'u': u, 'v': v, 'centre': c, 'points': Q}


def refus(e, etire):
    """pourquoi ne pas corriger ; None : le signal est net"""
    if e is None: return 'the eyes, the nose and the mouth are not all visible on both sides'
    if abs(e['tour_deg']) > TOUR: return f"the head is turned too much on the photo ({abs(e['tour_deg']):.0f} deg)"
    if np.isfinite(etire) and not .85 <= etire <= 1.15: return 'the whole face is stretched in depth: use Whole face depth first'
    g = max(abs(e['penche']), abs(e['tordu']))
    if g < NET: return f'nothing to correct, the face is within natural asymmetry ({g:.2f})'
    if e['reste_mm'] > 3 or e['desaccord'] > .4 * g: return 'the eyes, the nose and the mouth disagree: an expression or a real asymmetry, not a deformation'

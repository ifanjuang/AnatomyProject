"""Vraie profondeur d'un visage, mesuree sur d'autres photos de la meme personne (une ou plusieurs, un profil de preference).
Chaque repere du visage reste sur son rayon dans la photo de base : de face rien ne bouge, seule sa distance change. Les autres photos disent de combien :
un nez qui avance se voit de profil. On cherche ensemble la distance de chaque repere et la pose de la tete sur chaque photo.
Avec une seule photo de trois quarts, relief et rotation se confondent : la correction doit alors etre la meme a gauche et a droite, ce qui leve le doute.
C'est la CORRECTION qui est symetrique, jamais le visage : ses vraies differences restent. Bouche et machoire pesent moins, une expression n'est pas un defaut.
De profil, le bord du front, du nez, des levres et du menton est lu sur la photo elle-meme (contour) : le detecteur de reperes, lui, devine une partie du visage."""
import numpy as np

SOURIRE = {61, 291, 0, 17, 13, 14, 78, 308, 37, 267, 84, 314, 40, 270, 91, 321, 18, 200, 199, 175, 152, 148, 377, 176, 400, 149, 378, 150, 379, 136, 365, 172, 397, 58, 288}
PAIRES = ((33, 263), (133, 362), (159, 386), (145, 374), (105, 334), (70, 300), (107, 336), (66, 296), (98, 327), (48, 278), (129, 358), (45, 275), (50, 280), (205, 425), (36, 266), (117, 346), (101, 330), (118, 347), (123, 352),
          (116, 345), (187, 411), (207, 427), (61, 291), (37, 267), (84, 314), (40, 270), (91, 321), (103, 332), (67, 297), (54, 284), (21, 251), (162, 389), (127, 356), (234, 454), (93, 323), (132, 361), (58, 288), (172, 397), (136, 365), (150, 379), (149, 378), (148, 377), (104, 333), (108, 337), (69, 299), (188, 412), (196, 419), (126, 355), (142, 371), (203, 423), (212, 432), (214, 434), (202, 422), (204, 424))
MILIEU = (10, 151, 9, 8, 168, 6, 197, 195, 5, 4, 1, 2, 164, 0, 17, 18, 200, 199, 175, 152)
REPERES = np.array(sorted({i for p in PAIRES for i in p} | set(MILIEU)))
TOUR, SEULE = 15., 25.                                                                # degres : en dessous, une photo ne montre pas la profondeur ; SEULE : quand il n'y en a qu'une
MAUVAIS = 12.                                                             # % de la hauteur du visage : au-dela, ce n'est pas ce visage (profil juste : 5 a 8)
PROFIL = 45.                                                             # degres : a partir de la, le bord du visage est lu sur la photo
SILHOUETTE = (151, 9, 8, 168, 6, 197, 195, 5, 4, 1, 2, 164, 0, 17, 18, 200, 199, 175)
INSTABLE = 4.                                                           # % de l'ecart des yeux
BORD = 2.                                                                # poids du contour : 18 points contre 120 reperes
FOCALE = .25                                                              # liberte de la focale des photos ajoutees (log) : souvent inconnue


def rot(v):
    from scipy.spatial.transform import Rotation
    return Rotation.from_rotvec(v).as_matrix()


def tour(R): return float(np.degrees(np.arctan2(R[0, 2], R[2, 2])))


def depart(X, q, f, c):
    """pose de la tete X (centree) sur les reperes q ; perspective faible"""
    from scipy.spatial.transform import Rotation
    A = np.linalg.lstsq(np.c_[X, np.ones(len(X))], q, rcond=None)[0].T; s = np.linalg.norm(A[:, :3], axis=1).mean(); u, _, v = np.linalg.svd(A[:, :3] / s, full_matrices=False); M = u @ v; R = np.vstack([M, np.cross(M[0], M[1])])
    return np.r_[Rotation.from_matrix(R).as_rotvec(), (A[:, 3] - c) / f, np.log(f / s), 0.]


def mesure(Q, photos, lisse=.5, garde=.05, sym=1.5, bloc=.6, debut=None):
    """Q (478,3) : reperes de la photo de base poses sur la surface, camera de la photo, m ; non fini : illisible
    photos : [{'L': (478,2) pixels, 'taille': (l, h), 'f': focale en pixels ou None}]
    -> {'reperes', 'k' : facteur de distance par repere, 'tours', 'reste_avant', 'reste' (% de la hauteur du visage), 'poses'}"""
    if debut is None and garde < 1e3 and any(p.get('masque') is not None for p in photos):                                  # reperes d'abord : sur une tete trop plate, le nez ne depasse pas encore et le contour serait mal lu
        debut = mesure(Q, [{k: v for k, v in p.items() if k != 'masque'} for p in photos], lisse, garde, sym, bloc)
    from scipy.optimize import least_squares
    from scipy.sparse import lil_matrix
    from scipy.spatial import cKDTree
    I = REPERES[np.isfinite(Q[REPERES]).all(1)]; ix = {k: i for i, k in enumerate(I)}; n = len(I)
    if n < 60: raise ValueError('too much of the face is hidden on the base photo')
    P = Q[I]; m = np.median(P, 0); H = np.linalg.norm(Q[10] - Q[152]) if np.isfinite(Q[[10, 152]]).all() else 1.3 * np.ptp(P[:, 1]); ray = P / P[:, 2:]; w = np.where(np.isin(I, list(SOURIRE)), .35, 1.)
    dehors = P - (m + [0, 0, .75 * H]); dehors /= np.linalg.norm(dehors, axis=1, keepdims=True)                         # du centre de la tete vers la peau
    L = [np.asarray(p['L'], float)[I, :2] for p in photos]; f0 = [p.get('f') or 1.6 * max(p['taille']) for p in photos]; c = [np.array(p['taille'], float) / 2 for p in photos]; h = [np.linalg.norm(np.asarray(p['L'], float)[10, :2] - np.asarray(p['L'], float)[152, :2]) for p in photos]
    j = cKDTree(P[:, :2]).query(P[:, :2], k=7)[1][:, 1:]; a, b = np.repeat(np.arange(n), 6), j.ravel(); S = [(ix[x], ix[y]) for x, y in PAIRES if x in ix and y in ix]; sa, sb = np.array(S).T; e = np.linalg.norm(P[a] - P[b], axis=1) / H

    def projette(d, p, k, f): X = (P + ray * (d * H)[:, None] - m) @ rot(p[:3]).T; z = np.exp(p[5]); X = X + [p[3] * z, p[4] * z, z]; return X[:, :2] / X[:, 2:] * f * np.exp(p[6]) + c[k]
    def vus(p):
        R = rot(p[:3]); v = -(dehors @ R.T)[:, 2]; return np.clip((v - .05) / .3, .1, 1.)                               # un repere cache est devine par le detecteur : il pese peu
    creux = (P[:, 2] - np.median(P[:, 2])) / H; B_ = n + 7 * len(photos); X = np.zeros(B_ + 1); poses = []                    # derniere inconnue : etirement de tout le visage, presque libre ; seules les retouches locales sont freinees
    for k in range(len(photos)):
        x0 = np.r_[depart(P - m, L[k], f0[k], c[k]), 0.][:7]
        s = least_squares(lambda p: np.r_[((projette(np.zeros(n), p, k, f0[k]) - L[k]) / h[k] * 100 * w[:, None]).ravel(), p[6] / FOCALE], x0, loss='soft_l1', f_scale=1.5, max_nfev=80); poses.append(s.x); X[n + 7 * k:n + 7 * k + 7] = s.x
    V = [vus(p) * w for p in poses]; B = []
    d0, vu = (np.zeros(n), poses) if debut is None else (debut['d'], debut['poses'])
    for k, p in enumerate(photos):                                                                                          # contours : (photo, reperes du milieu, u, v, origine, hauteurs, avancees)
        R = rot(vu[k][:3]); g = -R[:2, 2]
        if p.get('masque') is None or abs(tour(R)) < PROFIL: continue
        v = R[:2, 1] / np.linalg.norm(R[:2, 1]); u = np.array([v[1], -v[0]]); u = u if u @ g > 0 else -u; q = projette(d0, vu[k], k, f0[k]); o = q.mean(0); C = contour(p['masque'], p['boite'], u, v, o); a_, b_ = (q - o) @ u, (q - o) @ v
        voisins = [a_[np.abs(b_ - y) < .05 * h[k]].max() for y in b_]                                                          # le bord n'est la ligne du milieu que de vrai profil : de trois quarts, le front montre l'arcade et le bas du visage l'autre joue
        J_ = np.array([i for i in range(n) if a_[i] >= voisins[i] - (.006 * h[k] if I[i] in SILHOUETTE else 1e-9)], int)
        bon = np.isfinite(C[:, 1]) if len(C) else np.zeros(0, bool)
        if bon.sum() > 9 and len(J_) >= 5: B.append((k, J_, u, v, o, C[bon, 0], C[bon, 1], C[:, 0], bon)); V[k] = V[k] * .5
    def bords(d, x):
        L_ = []
        for k, J_, u, v, o, hh, aa, h0, bon in B:
            q = projette(d, x[n + 7 * k:n + 7 * k + 7], k, f0[k])[J_] - o; e_ = (np.interp(q @ v, hh, aa) - q @ u) / h[k] * 100; L_.append(np.where(np.interp(q @ v, h0, bon) > .5, np.clip(e_, -15, 15), 0.) * w[J_])
        return L_
    nb = sum(len(b[1]) for b in B)

    def res(x):
        d = x[:n]; t = d + x[B_] * creux; r = [((projette(t, x[n + 7 * k:n + 7 * k + 7], k, f0[k]) - L[k]) / h[k] * 100 * V[k][:, None]).ravel() for k in range(len(photos))]
        return np.concatenate([*r, lisse * 100 * (d[a] - d[b]) * np.minimum(.05 / e, 1.), sym * 100 * (d[sa] - d[sb]), garde * 100 * d, x[n + 6:B_:7] / FOCALE, bloc * 100 * x[B_:], *(BORD * z for z in bords(t, x))])
    r_ = np.arange(n); m_ = 2 * n * len(photos); J = lil_matrix((m_ + len(a) + len(sa) + n + len(photos) + 1 + nb, len(X)), dtype=np.int8); J[:2 * n * len(photos), B_] = 1; J[m_ + len(a) + len(sa) + n + len(photos):, B_] = 1; i_ = J.shape[0] - nb
    for k, J_, *_ in B: J[i_ + np.arange(len(J_)), J_] = 1; J[i_:i_ + len(J_), n + 7 * k:n + 7 * k + 7] = 1; i_ += len(J_)
    for k in range(len(photos)):
        for y in (0, 1): J[2 * n * k + 2 * r_ + y, r_] = 1
        J[2 * n * k:2 * n * (k + 1), n + 7 * k:n + 7 * k + 7] = 1; J[m_ + len(a) + len(sa) + n + k, n + 7 * k + 6] = 1
    o = m_ + np.arange(len(a)); J[o, a] = 1; J[o, b] = 1; o = m_ + len(a) + np.arange(len(sa)); J[o, sa] = 1; J[o, sb] = 1; J[m_ + len(a) + len(sa) + r_, r_] = 1
    s = least_squares(res, X, jac_sparsity=J, loss='soft_l1', f_scale=1.5, max_nfev=60, x_scale=np.r_[np.full(n, .05), np.tile([.1, .1, .1, .02, .02, .05, .1], len(photos)), .1]); d = s.x[:n] + s.x[B_] * creux
    q = lambda d_, x: [float(np.sqrt(np.average(((projette(d_, x[k], k, f0[k]) - L[k]) ** 2).sum(1), weights=V[k])) / h[k] * 100) for k in range(len(photos))]
    fin = [s.x[n + 7 * k:n + 7 * k + 7] for k in range(len(photos))]
    return {'reperes': I, 'd': d, 'k': 1 + d * H / P[:, 2], 'tours': [tour(rot(p[:3])) for p in fin], 'reste_avant': q(np.zeros(n), poses), 'reste': q(d, fin), 'poses': fin, 'hauteur': float(H), 'bords': {b[0]: [float(np.sqrt(np.mean(z ** 2))) for z in (y, t_)] for b, y, t_ in zip(B, bords(np.zeros(n), np.concatenate([np.zeros(n), *poses, [0]])), bords(d, s.x))}}


def contour(masque, boite, u, v, o):
    """bord du visage le long de l'axe v (haut-bas du visage), dans le sens u ou il regarde. masque : masques_visage.py ; -> (hauteurs, avancees) en pixels de la photo, depuis o"""
    from scipy.ndimage import binary_opening, gaussian_filter1d, label
    H, W = masque.shape; e = np.array([(boite[2] - boite[0]) / W, (boite[3] - boite[1]) / H]); m = binary_opening(masque == 1, iterations=3); l, n = label(m)
    if not n: return np.zeros((0, 2))
    m = l == 1 + np.argmax(np.bincount(l.ravel())[1:]); y, x = np.nonzero(m); q = (np.stack([x, y], 1) + .5) * e + boite[:2] - o; a, b = q @ u, q @ v; pas = 2 * e.max(); c = np.round(b / pas).astype(int); c0 = c.min(); t = np.full(np.ptp(c) + 1, -np.inf); np.maximum.at(t, c - c0, a)
    h = (np.arange(len(t)) + c0) * pas; ok = np.isfinite(t); p = o + np.outer(np.where(ok, t, 0) + 5 * e.max(), u) + np.outer(h, v); i = ((p - boite[:2]) / e).astype(int); ded = (i[:, 0] >= 0) & (i[:, 1] >= 0) & (i[:, 0] < W) & (i[:, 1] < H)
    ok &= ded; ok[ok] = masque[i[ok, 1], i[ok, 0]] == 0                                                                       # au-dela du bord : le fond. Cheveux, main ou habit cachent le vrai bord
    return np.stack([h, np.where(ok, t, np.nan)], 1)


def pose_seule(Q, photo):
    """ce qui reste d'ecart quand la tete Q est posee sur une photo sans changer de forme"""
    return mesure(Q, [photo], garde=1e4, bloc=1e4)['reste_avant'][0]


def essaie(Q, photos):
    """(mesure sur toutes les photos utiles, bilan). Chaque photo est aussi cachee a son tour : la forme lue sur les autres doit mieux tomber sur elle, sinon le fix se refuse"""
    M = mesure(Q, photos); bon = [k for k, r in enumerate(M['reste_avant']) if r < MAUVAIS]
    if not bon: raise ValueError('the added photos do not match this face')
    t = SEULE if len(bon) == 1 else TOUR
    if max(abs(M['tours'][k]) for k in bon) < t: raise ValueError(f'the added photos are all seen from the front: add a profile or a three-quarter photo ({t:.0f} deg at least)')
    L = [photos[k] for k in bon]; M = mesure(Q, L) if len(L) < len(photos) else M; C = []
    for k in range(len(L)) if len(L) > 1 else ():
        if max(abs(M['tours'][i]) for i in range(len(L)) if i != k) < TOUR: continue                                          # sans elle, plus rien ne montre la profondeur
        m = mesure(Q, L[:k] + L[k + 1:]); C.append((M['reste_avant'][k], pose_seule(pose_sur(Q, m), L[k])))
    if C and np.mean([b for _, b in C]) > np.mean([a for a, _ in C]): raise ValueError('the photos disagree: the measured depth does not hold on a hidden photo')
    R = [{k: v for k, v in p.items() if k != 'masque'} for p in L]                                                           # sur les reperes seuls : le bord depend de la forme de depart, il ne peut pas juger
    x, y, z = saillie(Q), saillie(pose_sur(Q, mesure(Q, R))), saillie(pose_sur(Q, mesure(Q, R, bloc=1e4)))                              # deux facons de resoudre le meme probleme : des photos suffisantes donnent la meme reponse
    if abs(y - z) > max(INSTABLE, .5 * abs(y - x)): raise ValueError('these photos do not settle the depth: add a sharper or more turned one')
    return M, {'photos': len(L), 'ecartees': len(photos) - len(L), 'tours_deg': [round(t) for t in M['tours']], 'reste_avant': [round(x, 2) for x in M['reste_avant']], 'reste': [round(x, 2) for x in M['reste']], 'contours': [[round(x, 2) for x in M['bords'][k]] if k in M['bords'] else None for k in range(len(L))], 'cachees': [[round(a, 2), round(b, 2)] for a, b in C]}


def pose_sur(Q, M):
    """reperes de la base a leur nouvelle distance"""
    q = Q.copy(); q[M['reperes']] *= M['k'][:, None]; return q


def saillie(Q):
    """avancee du nez devant les joues, en % de l'ecart des coins externes des yeux"""
    m = lambda *k: Q[list(k)].mean(0); x = Q[263] - Q[33]; L = np.linalg.norm(x); x = x / L; y = m(61, 291) - m(33, 263); y -= x * (y @ x); y /= np.linalg.norm(y); return float(-(m(1, 4) - m(50, 280)) @ np.cross(x, y) / L * 100)


def etend(Q, M, px, K):
    """facteur de distance en chaque pixel px (n,2) : lisse entre les reperes, et celui du bord du visage au-dela (cheveux, cou, oreilles suivent sans dechirure)"""
    P = Q[M['reperes']]; q = P[:, :2] / P[:, 2:] * [K[0, 0], K[1, 1]] + [K[0, 2], K[1, 2]]; h = M['hauteur'] * K[0, 0] / np.median(P[:, 2]); dz = (M['k'] - 1) * P[:, 2]
    from scipy.interpolate import RBFInterpolator
    from scipy.ndimage import map_coordinates
    c, r = np.median(q, 0), h; t = np.linspace(-1.6, 1.6, 97); g = np.stack(np.meshgrid(t, t), -1).reshape(-1, 2); f = RBFInterpolator((q - c) / r, dz, kernel='thin_plate_spline', smoothing=2e-3)
    from scipy.spatial import cKDTree
    e, i = cKDTree((q - c) / r).query(g, k=12); w = 1 / (e + .02) ** 2; loin = (dz[i] * w).sum(1) / w.sum(1); s = np.clip(e[:, 0] / .12, 0, 1); s = s * s * (3 - 2 * s); G = ((1 - s) * np.clip(f(g), dz.min(), dz.max()) + s * loin).reshape(97, 97)
    from scipy.ndimage import gaussian_filter
    G = gaussian_filter(G, 1.); x = ((np.asarray(px, float) - c) / r + 1.6) / 3.2 * 96; return map_coordinates(G, [x[:, 1], x[:, 0]], order=1, mode='nearest')


def applique(N, Q, M, K):
    """nuage corrige : chaque point glisse sur son rayon de la valeur lue a son pixel. Les gaussiennes s'etirent avec la surface, sinon une joue plus creusee se crible de trous"""
    from scipy.spatial.transform import Rotation
    P = N['P']; f = np.array([K[0, 0], K[1, 1]]); px = P[:, :2] / P[:, 2:] * f + [K[0, 2], K[1, 2]]; e = 2.; dz = etend(Q, M, px, K); k = np.clip(1 + dz / P[:, 2], .7, 1.4); T = P * k[:, None]
    g = np.stack([(etend(Q, M, px + e * np.eye(2)[i], K) - etend(Q, M, px - e * np.eye(2)[i], K)) / (2 * e) for i in (0, 1)], 1) * f / P[:, 2:]; g = np.clip(g, -3, 3)                         # m de profondeur par m de cote
    J = np.eye(3)[None] * k[:, None, None]; r = P / P[:, 2:]; J = J + r[:, :, None] * np.concatenate([g, np.zeros((len(P), 1))], 1)[:, None]
    A = J @ (Rotation.from_quat(N['q'][:, [1, 2, 3, 0]]).as_matrix() * N['s'][:, None]); U, S, _ = np.linalg.svd(A); U[..., 2] *= np.sign(np.linalg.det(U))[:, None]
    return {**N, 'P': T, 's': S, 'q': Rotation.from_matrix(U).as_quat()[:, [3, 0, 1, 2]]}

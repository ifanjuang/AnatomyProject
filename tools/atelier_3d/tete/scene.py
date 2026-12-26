"""Sol et mouvement de camera, d'apres la profondeur (Depth Pro 2) et des points du decor suivis d'une image a l'autre. La personne est ecartee.
Repere : la camera de la premiere image ; x a droite, y en bas, z vers le fond, en metres ESTIMES (la profondeur vient d'un modele, pas d'une mesure)."""
import numpy as np


def nuage(D, f):
    h, w = D.shape; v, u = np.mgrid[:h, :w]; return np.dstack([(u - (w - 1) / 2) / f * D, (v - (h - 1) / 2) / f * D, D])


def corps(D, f, personne, pas=5):
    """quelques points de la personne, pour savoir jusqu'ou elle descend"""
    X = nuage(D, f)[::pas, ::pas]; return X[personne[::pas, ::pas] & np.isfinite(D[::pas, ::pas]) & (D[::pas, ::pas] > .1)].astype(np.float64)


def sol(D, f, personne, essais=400, tol=.02, autres=None):
    """autres : points de la personne vus sur d'autres images. plan (n vers le haut, hauteur de la camera au-dessus) et masque du sol, ou None. L'appareil est suppose tenu a peu pres droit (45 degres au plus)"""
    p = max(1, max(D.shape) // 220); d = D[::p, ::p].astype(np.float64); X = nuage(D, f)[::p, ::p].astype(np.float64); libre = ~personne[::p, ::p] & np.isfinite(d) & (d > .1) & (d < 60)
    n = np.cross(np.gradient(X, axis=1), np.gradient(X, axis=0)); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12); n *= np.where(n[..., 1:2] > 0, -1, 1)
    c = libre & (n[..., 1] < -.7) & (X[..., 1] / X[..., 2] > -.2); P, Q, Nq = X[libre], X[c], n[c]; C = X[personne[::p, ::p] & np.isfinite(d) & (d > .1)] if autres is None else autres
    if len(Q) < .006 * d.size: return None
    # rien de notable sous un vrai sol : sous une table il y a la piece, ou les jambes de la personne
    dessous = lambda m, o: (P @ m - o @ m < -3 * tol * P[:, 2]).mean() >= .05 or (len(C) >= 20 and (C @ m - o @ m < -.1 - 2 * tol * C[:, 2]).mean() >= .04)
    r = np.random.default_rng(0); mieux = (0, None, None)
    for i in r.integers(0, len(Q), essais):
        m = Nq[i]; e = Q @ m - Q[i] @ m; bon = (np.abs(e) < tol * Q[:, 2]) & (Nq @ m > .9)
        if bon.sum() > mieux[0] and not dessous(m, Q[i]): mieux = (int(bon.sum()), m, bon)
    if mieux[0] < .006 * d.size: return None
    bon = mieux[2]
    for _ in range(3):
        o = Q[bon].mean(0); m = np.linalg.svd(Q[bon] - o, full_matrices=False)[2][2]; m = -m if m[1] > 0 else m; bon = np.abs((Q - o) @ m) < tol * Q[:, 2]
    if m[1] > -.7 or -o @ m < .05 or dessous(m, o): return None
    return m, float(-o @ m), (np.abs(nuage(D, f) @ m - o @ m) < 1.5 * tol * D) & ~personne


def fixe(D, f, personnes):
    """camera sur pied : toutes les images voient le meme decor. -> (cameras, plans) ; la mediane des profondeurs efface le bruit et la personne qui passe"""
    K = [~p & np.isfinite(d) & (d > .1) for d, p in zip(D, personnes)]; E = []
    for d, k in zip(D, K): c = k & K[0]; E.append(float(np.median(D[0][c] / d[c])) if c.sum() > .02 * c.size else 1.)
    with np.errstate(all='ignore'):
        import warnings; warnings.simplefilter('ignore', RuntimeWarning); M = np.nanmedian(np.stack([np.where(k, d * e, np.nan) for d, k, e in zip(D, K, E)]), 0)
    cache = ~np.isfinite(M); M = np.where(cache, D[0], M).astype(np.float32); C = [corps(d * e, f, p) for d, e, p in zip(D, E, personnes)]; P = sol(M, f, cache, autres=np.concatenate(C))
    return [(np.eye(3), np.zeros(3), e, 0) for e in E], [None if P is None else (P[0], P[1] / e, P[2] & ~p) for e, p in zip(E, personnes)]


def points(gris, personne):
    import cv2
    k = max(3, max(gris.shape) // 60) | 1; m = 255 * (cv2.dilate(personne.astype(np.uint8), np.ones((k, k), np.uint8)) == 0).astype(np.uint8); P = cv2.goodFeaturesToTrack(gris, 1200, .005, max(5, max(gris.shape) // 160), mask=m)
    return np.zeros((0, 2), np.float32) if P is None else P.reshape(-1, 2)


def suit(a, b, P):
    import cv2
    o = dict(winSize=(25, 25), maxLevel=4); Q, s, _ = cv2.calcOpticalFlowPyrLK(a, b, P.reshape(-1, 1, 2), None, **o); R, t, _ = cv2.calcOpticalFlowPyrLK(b, a, Q, None, **o)
    return Q.reshape(-1, 2), (s.ravel() > 0) & (t.ravel() > 0) & (np.linalg.norm(R.reshape(-1, 2) - P, axis=1) < 1)


def lit(D, P): x = np.rint(P).astype(int); return D[x[:, 1].clip(0, D.shape[0] - 1), x[:, 0].clip(0, D.shape[1] - 1)].astype(np.float64)


def camera(G, D, f, personnes):
    """[(R, t, echelle, points d'accord)] par image, None si perdue ; X_camera = R X + t. L'echelle remet la profondeur de chaque image a celle de la premiere"""
    import cv2
    h, w = G[0].shape; K = np.array([[f, 0, (w - 1) / 2], [0, f, (h - 1) / 2], [0, 0, 1.]])

    def depart(k, R, t, s):
        P = points(G[k], personnes[k]); z = lit(D[k], P) * s; ok = np.isfinite(z) & (z > .1) & (z < 60); P, z = P[ok], z[ok]; X = np.c_[(P - [K[0, 2], K[1, 2]]) / f, np.ones(len(P))] * z[:, None]; return P, (X - t) @ R
    R, t, s = np.eye(3), np.zeros(3), 1.; P, X = depart(0, R, t, s); S = [(R, t, s, len(P))]; n0 = len(P)
    for k in range(1, len(G)):
        if len(P):
            P, ok = suit(G[k - 1], G[k], P.astype(np.float32)); x = np.rint(P).astype(int); ok &= (x >= 0).all(1) & (x < [w, h]).all(1); ok[ok] &= ~personnes[k][x[ok, 1], x[ok, 0]]; P, X = P[ok], X[ok]
        bon = None
        if len(P) >= 12:
            v, _ = cv2.Rodrigues(R); r, v, u, i = cv2.solvePnPRansac(X, P.astype(np.float64), K, None, v.copy(), t.reshape(3, 1).copy(), True, 200, 2.5, .999)
            if r and i is not None and len(i) >= max(12, .4 * len(P)): i = i.ravel(); v, u = cv2.solvePnPRefineLM(X[i], P[i].astype(np.float64), K, None, v, u); bon = i
        if bon is None: S.append(None); P, X = depart(k, R, t, s); n0 = len(P); continue      # perdue : on repart de la derniere place connue
        R, t = cv2.Rodrigues(v)[0], u.ravel(); z = (X[bon] @ R.T + t)[:, 2] / np.maximum(lit(D[k], P[bon]), 1e-3); s = float(np.median(z)); S.append((R, t, s, len(bon)))
        if len(bon) < max(60, .5 * n0): P, X = depart(k, R, t, s); n0 = len(P)
    return S


def angles(R):
    """panoramique (a droite +), bascule (vers le haut +), roulis (horaire +), en degres"""
    A = R.T; return [float(np.degrees(x)) for x in (np.arctan2(A[0, 2], A[2, 2]), np.arcsin(np.clip(-A[1, 2], -1, 1)), np.arctan2(A[1, 0], A[1, 1]))]


def sol_commun(Pl, S):
    """un seul sol pour la video, dans le repere de la premiere image : mediane des plans trouves"""
    L = [(c[0].T @ p[0], p[1] * c[2] + p[0] @ c[1]) for p, c in zip(Pl, S) if p and c]
    if len(L) < max(1, .3 * len(Pl)): return None
    n = np.median([x[0] for x in L], 0); n /= np.linalg.norm(n); return n, float(np.median([x[1] for x in L]))


def bilan(S, profondeur):
    """-> (positions, angles, texte)"""
    C = np.array([-c[0].T @ c[1] if c else [np.nan] * 3 for c in S]); A = np.array([angles(c[0]) if c else [np.nan] * 3 for c in S]); perdues = sum(c is None for c in S)
    d = float(np.nanmax(np.linalg.norm(C - C[0], axis=1))); a = float(np.nanmax(np.abs(A - A[0]))); mobile = d > max(.01 * profondeur, .02) or a > .5
    return C, A, ('caméra mobile' if mobile else 'caméra fixe') + f' : {100 * d:.0f} cm et {a:.1f}° au plus' + (f' ; perdue sur {perdues} image(s), trajet incertain ensuite' if perdues else '')


def dessine(a, masque, n, h, R, t, f, pas=.5):
    """sol teinte et quadrille tous les 50 cm"""
    import cv2
    if masque is not None: a[masque] = (a[masque] * .65 + np.array([0, 184, 148]) * .35).astype(np.uint8)
    H, W = a.shape[:2]; o = -n * h; e = np.cross(n, [0, 0, 1.]); e /= np.linalg.norm(e); g = np.cross(e, n); L = np.arange(-6, 6.01, pas)
    c = lambda q: q @ R.T + t; b = np.arange(0, 12.01, .1)
    for M in [o + e * x + np.outer(b, g) for x in L] + [o + g * y + np.outer(np.arange(-6, 6.01, .1), e) for y in np.arange(0, 12.01, pas)]:
        q = c(M); v = q[:, 2] > .2; q = q[v]
        if len(q) < 2: continue
        p = np.c_[q[:, 0] / q[:, 2] * f + (W - 1) / 2, q[:, 1] / q[:, 2] * f + (H - 1) / 2]; x = np.rint(p).astype(int); dans = ((x >= 0) & (x < [W, H])).all(1)
        if masque is not None: dans &= masque[x[:, 1].clip(0, H - 1), x[:, 0].clip(0, W - 1)]
        for i in np.flatnonzero(dans[1:] & dans[:-1]): cv2.line(a, x[i].tolist(), x[i + 1].tolist(), (255, 255, 255), 1, cv2.LINE_AA)

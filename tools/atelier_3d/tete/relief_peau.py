"""Relief fin de la peau, en millimetres : pores, grain, plis des levres, et ce que les photos montrent. Un seul relief, d'ou sortent le deplacement, la normal map, la rugosite, la brillance et l'ombre des creux.
Les cellules de la peau, les pores et les plis des levres sont generes : ils sont a la bonne taille et au bon endroit, mais ce ne sont pas ceux de la personne."""
import numpy as np

AMPLITUDE = .5                                                             # deplacement : gris moyen = 0, noir et blanc = -/+ 0,5 mm


def reseau(C, maille, angle, etire, graine, tour=0):
    """cellules de la peau : distances (en mailles) aux trois germes les plus proches. maille : pixels ; angle, etire : sens et force de la tension, par pixel ; tour : nombre de mailles au bout duquel le motif se repete. GPU si possible"""
    try: import gsplat_env, torch
    except ImportError: import torch
    d = 'cuda' if torch.cuda.is_available() else 'cpu'; g = torch.Generator(device='cpu').manual_seed(graine); n = int(C / maille) + 8; G = (torch.rand(n, n, 2, generator=g) * .9 + .05).to(d); R = np.empty((3, C, C), np.float32); t = lambda x: torch.from_numpy(np.ascontiguousarray(x, np.float32)).to(d)
    with torch.no_grad():
        for a in range(0, C, 256):
            b = min(C, a + 256); y, x = torch.meshgrid(torch.arange(a, b, device=d) / maille + 3, torch.arange(C, device=d) / maille + 3, indexing='ij'); iy, ix = y.long(), x.long(); c, s, e = torch.cos(t(angle[a:b])), torch.sin(t(angle[a:b])), t(etire[a:b]); F = torch.full((3, *x.shape), 9., device=d)
            for v in range(-2, 3):
                for u in range(-2, 3):
                    q = G[(iy + v) % tour, (ix + u) % tour] if tour else G[iy + v, ix + u]; X, Y = ix + u + q[..., 0] - x, iy + v + q[..., 1] - y; r = torch.sqrt(((X * c + Y * s) / e) ** 2 + (Y * c - X * s) ** 2 * e); F = torch.cat([F, r[None]]).topk(3, 0, largest=False, sorted=True)[0]
            R[:, a:b] = F.cpu().numpy()
    return R


def tension(at, yeux, bouche):
    """sens des plis fins, dans l'image, et leur force : autour des yeux et de la bouche, en travers du front, de biais sur les joues ; le visage est a peu pres droit dans les deux UV"""
    x, y = at['px'], at['py']; A = np.zeros((2, *x.shape), np.float32); f = np.zeros_like(x)
    def met(vx, vy, w):                                                    # une orientation n'a pas de signe : moyenne des angles doubles
        a = 2 * np.arctan2(-vy, vx); A[0] += w * np.cos(a); A[1] += w * np.sin(a)
    front = np.clip((y - yeux[:, 1].mean() - 18) / 10, 0, 1); met(np.ones_like(x), 0 * x, front * .8 + .02); met(np.sign(x) * .75, -np.ones_like(x), (1 - front) * .45 * np.clip(np.abs(x) / 15, 0, 1)); f += .5 * front + .35 * (1 - front) * np.clip(np.abs(x) / 15, 0, 1)
    for c, r in ((yeux[0], 17), (yeux[1], 17), (bouche, 24)): dx, dy = x - c[0], y - c[1]; w = np.exp(-(dx * dx + dy * dy) / (r * r)); met(-dy, dx, 2.5 * w); f += .9 * w
    return .5 * np.arctan2(A[1], A[0]), 1 + np.clip(f, 0, 1) * .55


def grain(C, e, at, yeux, bouche, rnd, flou):
    """hauteur en mm : cellules separees par des sillons, un pore a certains croisements, et des bosses plus larges"""
    b = lambda mm, a: flou(rnd.standard_normal((C, C)).astype(np.float32), mm / e) * (mm / e) * 3.5 * a; ang, etire = tension(at, yeux, bouche); ang = ang + b(1.5, .16); h = b(.55, .008) + b(1.6, .008); g = int(rnd.randint(1 << 30)); croise = None
    for mm, prof, large in ((.95, .026, .16), (.42, .016, .2)):
        F = reseau(C, max(3., mm / e), ang, etire, g + int(mm * 100)); h -= prof * np.exp(-(F[1] - F[0]) / large) * np.clip(1 + b(1.2, .22), .6, 1.5)
        if croise is None: croise = np.exp(-((F[2] - F[0]) / .2) ** 2) * np.clip(.25 + b(.9, .9), 0, 1.4)
    return h, flou(croise, max(.6, .06 / e))


def levres(P, bords, rnd):
    """creux de 0 a 1 des plis verticaux ; P : positions (n, 2) en mm, bords : {haut, bas, dedans_haut, dedans_bas} en lignes (x, y) en mm. Rend les creux et la place entre contact (0) et bord (1)"""
    en = lambda L, x: np.interp(x, *L[np.argsort(L[:, 0])].T); x, y = P.T; dh, db = en(bords['dedans_haut'], x), en(bords['dedans_bas'], x); haut = y > (dh + db) / 2; t = np.where(haut, (y - dh) / np.maximum(en(bords['haut'], x) - dh, 1), (db - y) / np.maximum(db - en(bords['bas'], x), 1)); x0 = bords['haut'][:, 0].mean(); demi = np.ptp(bords['haut'][:, 0]) / 2; c = np.zeros(len(P), np.float32); u = (x - x0) / demi
    f = rnd.uniform(.3, 1.1, (6, 2)); ph = rnd.uniform(0, 6.3, 6); w = sum(np.sin(x * a + y * b + q) for (a, b), q in zip(f, ph)) * .13      # les plis ondulent un peu
    for cote in (True, False):
        s = (x - x0) / (1 + .22 * np.clip(t, 0, 1.2)) + w                  # en eventail, plus ecartes vers le bord
        for ecart, prof, large in ((1.9, 1., .2), (.75, .32, .11)):
            k = np.arange(-demi, demi, ecart); k = k + rnd.uniform(-.35, .35, len(k)) * ecart
            for a in k: d = rnd.uniform(-.15, .2); z = rnd.uniform(.7, 1.05); m = (haut == cote) & (np.abs(s - a) < 4 * large) & (t > d) & (t < z); c[m] = np.maximum(c[m], prof * rnd.uniform(.45, 1) * np.exp(-((s[m] - a) / large) ** 2) * np.sin(np.pi * (t[m] - d) / (z - d)) ** .6)
    return c * np.clip((1 - np.abs(u)) * 5, 0, 1), t


def relief(at, pas, det, o, bords, rebord, rnd, flou, creux=0.):
    """hauteur en mm et vernis (0 a 1). at : zones 0 a 1 et positions px, py, pz en mm ; det : grain des photos (log) ou None ; rebord : points du bord des paupieres"""
    import cv2; from scipy.spatial import cKDTree; r_grain, r_levres = (np.random.RandomState(rnd.randint(1 << 30)) for _ in range(2))      # tirages a part : sans les pores, les plis des levres restent les memes
    C = len(pas); e = float(np.median(pas[at['visage'] > .5])) if (at['visage'] > .5).any() else .1; lev = np.clip(at['levres'], 0, 1); lisse = np.clip(1 - 2 * lev - 1.5 * at['yeux'], 0, 1); h = np.zeros((C, C), np.float32); vernis = np.full((C, C), .03, np.float32) + .07 * flou(np.clip(at['nez'], 0, 1), 5 / e)
    h += flou(rnd.standard_normal((C, C)).astype(np.float32), .12 / e) * (.12 / e) * .012 * (lisse * .8 + .2)
    pres = np.nonzero(at['yeux'] > .2); bord = np.full((C, C), 9., np.float32)
    if len(pres[0]): bord[pres] = np.minimum(cKDTree(rebord).query(np.stack([at[k][pres] for k in ('px', 'py', 'pz')], 1), distance_upper_bound=9)[0], 9)
    if o['pores']:
        yeux = np.array([rebord[rebord[:, 0] < 0].mean(0), rebord[rebord[:, 0] >= 0].mean(0)])[:, :2]; g, p = grain(C, e, at, yeux, bords['dedans_haut'].mean(0), r_grain, flou); d = np.clip(.45 + .45 * at['visage'] + .2 * at['nez'], 0, 1); h += g * np.maximum.reduce([lisse * d, .7 * lev, .6 * np.clip(1.5 * at['yeux'], 0, 1) * np.clip((bord - 1.2) / 2.5, 0, 1)]) - .075 * p * lisse * np.clip(.25 + .4 * at['visage'] + .6 * at['nez'], 0, 1)
    if det is not None: f = det - flou(det, .6 / e); h += np.clip(f * .3, -.08, .04) * (1 - np.clip(at['sourcils'], 0, 1))      # le fin seulement : une tache de rousseur n'est pas un trou
    i = np.nonzero(lev > .02)
    if o['levres'] and len(i[0]):
        c, t = levres(np.stack([at['px'][i], at['py'][i]], 1), bords, r_levres); m = np.clip(lev[i] * 1.6, 0, 1); H = np.zeros_like(h); H[i] = -.24 * c * m + .05 * m * np.exp(-((t - 1) / .12) ** 2); h += flou(H, .8); V = np.zeros_like(h); V[i] = m * (.75 - .35 * c); vernis = np.maximum(vernis, flou(V, 2))
    elif len(i[0]): V = np.zeros_like(h); V[i] = .75 * lev[i]; vernis = np.maximum(vernis, V)
    if len(pres[0]): V = np.zeros_like(h); V[pres] = .9 * np.exp(-(bord[pres] / 1.1) ** 2); vernis = np.maximum(vernis, flou(V, 2))
    v = np.clip(1 - creux, 0, 1); return np.clip(h * o['relief'] * 2, -AMPLITUDE, AMPLITUDE) * v, vernis * v + .9 * (1 - v)


def deplacement(h): return np.round((np.clip(h / (2 * AMPLITUDE), -.5, .5) + .5) * 65535).astype(np.uint16)


def pentes(h, pas):
    """pente en x et y de l'image"""
    import cv2; return cv2.Sobel(h, cv2.CV_32F, 1, 0, scale=.125) / pas, cv2.Sobel(h, cv2.CV_32F, 0, 1, scale=.125) / pas


def volume_normales(nor, pas, flou, portee=6.):
    """hauteur en mm dont la normal map est la pente (Poisson, par Fourier) ; portee en mm : au-dela, la forme est deja dans le maillage"""
    import cv2
    r = lambda a: cv2.resize(a, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA); n = r(nor); p = r(pas) * 2; z = np.maximum(n[..., 2], .35); gx, gy = -n[..., 0] / z * p, n[..., 1] / z * p
    u, v = np.meshgrid(np.fft.rfftfreq(p.shape[1]) * 2 * np.pi, np.fft.fftfreq(p.shape[0]) * 2 * np.pi); q = u * u + v * v; q[0, 0] = 1; h = np.fft.irfft2(-1j * (u * np.fft.rfft2(gx) + v * np.fft.rfft2(gy)) / q, s=p.shape).astype(np.float32)
    e = float(np.median(p[np.abs(n[..., 0]) > 1e-3])) if (np.abs(n[..., 0]) > 1e-3).any() else .2; return cv2.resize(h - flou(h, portee / e), pas.shape[::-1], interpolation=cv2.INTER_CUBIC)


def sens_poils(X, N, zones, reperes):
    """par sommet de la tete : sens de pousse (tangent, 3D) et quantite de poils (0 a 1). Regles d'anatomie generales, pas lues sur la personne :
    en etoile depuis l'epi sur le crane, vers l'exterieur sur les sourcils et le front, vers le bas et l'exterieur sur les joues, vers le bas sur le cou"""
    from scipy.spatial import cKDTree
    unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9); c = zones('scalp'); haut = X[c, 1].max(); milieu = (X[c, 2].max() + X[c, 2].min()) / 2; epi = X[c][np.argmin(np.linalg.norm(X[c] - [-.012, haut - .012, milieu - .045], axis=1))]
    nez = X[zones('nose')].mean(0); cote = np.sign(X[:, 0]); front = X[:, 1] > nez[1] + .035; S = np.stack([cote * np.where(front, .9, .55), np.where(front, .25, -1.), np.full(len(X), -.35)], 1); d = np.zeros(len(X)); d[zones('face')] = .3; d[zones('forehead')] = .2; k = zones('neck'); S[k] = [0, -1, 0]; d[k] = .15
    r = X[c] - epi; S[c] = r + .3 * np.cross(N[c], r); d[c] = 1; b = reperes(X, [70, 63, 105, 66, 107, 336, 296, 334, 293, 300]); e, i = cKDTree(b).query(X); m = e < .011; dedans = np.isin(i, [4, 5]); S[m] = np.stack([cote * np.where(dedans, .5, 1), np.where(dedans, .9, .12), np.full(len(X), -.2)], 1)[m]; d[m] = .9
    for q in ('lips', 'left_eyeball', 'right_eyeball'): d[zones(q)] = 0
    d[zones('nose')] = .05; return unit(S - N * (S * N).sum(1, keepdims=True)), d

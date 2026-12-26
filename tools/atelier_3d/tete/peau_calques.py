"""Calques de peau : taches separees, raccord du crane, des oreilles et du cou, gros plan du visage avec son propre UV. Images en flottants, 0 a 255 ; flou et etend viennent de topologie.py"""
import numpy as np


def trouve_taches(I, zone, pas):
    """taches rondes plus sombres que la peau autour (rousseur, grains de beaute) : masque doux 0 a 1. pas : mm par texel"""
    import cv2; from topologie import flou
    px = lambda mm: max(1, int(round(mm / pas))); g = np.log(np.clip(flou(I.mean(-1).astype(np.float32), max(.8, .08 / pas)), 4, 255)); d = cv2.morphologyEx(g, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px(1.6) + 1,) * 2)) - g
    k, l, s, _ = cv2.connectedComponentsWithStats(((d > .055) & zone).astype(np.uint8), connectivity=4); a, b = np.maximum(s[:, 2], s[:, 3]), np.minimum(s[:, 2], s[:, 3]); A = s[:, 4] * pas * pas; bon = (A > .1) & (A < 9) & (a < 1.8 * b) & (s[:, 4] > .42 * a * b); bon[0] = False; m = bon[l]
    r = px(.18); return np.clip(flou(cv2.dilate(m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)).astype(np.float32), max(.8, .1 / pas)), 0, 1), int(bon.sum())


def sans_taches(I, m):
    """la peau d'a cote remplace les taches, avec un peu de son grain"""
    from topologie import etend, flou
    f = etend(I, (m < .02).astype(np.float32), 8, 2); gr = np.clip(I - flou(I, 4), -8, 8) * (m < .02)[..., None]; return I * (1 - m[..., None]) + (f + np.roll(gr, (0, 70), (0, 1))) * m[..., None]


def desaccord(face, cote, vu, pas):
    """0 a 1 : traits sombres d'une photo de cote que la photo principale ne montre pas au meme endroit (cils et meches passes devant la peau). vu : la ou la photo principale voit la peau ; face et cote en logarithme"""
    import cv2; from topologie import flou
    g = lambda L: flou(L.mean(-1).astype(np.float32), .35 / pas); a, b = g(face), g(cote); d = (b - flou(b, 5 / pas)) - np.minimum(a - flou(a, 5 / pas), 0); m = ((d < -.16) & vu).astype(np.uint8); n = 2 * int(1.6 / pas) + 1
    return np.clip(flou(cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))).astype(np.float32), .5 / pas) * 1.3, 0, 1)


def cils_effaces(I, w, pas):
    """w : 0 a 1, paupieres. Les traits sombres plus fins que .9 mm (cils projetes sur la peau) prennent la couleur d'a cote ; un trait de maquillage, plus large, reste"""
    import cv2; from topologie import flou
    n = 2 * max(1, int(round(.45 / pas))) + 1; k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)); f = flou(cv2.morphologyEx(I.astype(np.float32), cv2.MORPH_CLOSE, k), .25 / pas); r = np.clip((f - I).mean(-1) / 14, 0, 1); r = (flou(r, .1 / pas) * w)[..., None]; return I * (1 - r) + f * r


def un_cote(h, q, pas, miroir):
    """0 a 1 : grandes marques sombres (plus de 25 mm2) que l'autre cote du visage n'a pas : ombre du nez, meche. h : detail en logarithme ; q : 0 a 1, ou il est connu. Les taches et grains de beaute, plus petits, restent"""
    import cv2; from topologie import flou
    w = flou(q, 1.5 / pas) + 1e-4; g = flou(h.mean(-1) * q, 1.5 / pas) / w; J, n = (miroir(a[..., None])[..., 0] for a in (g, w)); e = np.where((w > .5) & (n > .5), J - g, 0); k, l, s, _ = cv2.connectedComponentsWithStats((e > .045).astype(np.uint8), connectivity=4); bon = s[:, 4] * pas * pas > 25; bon[0] = False
    return np.clip(flou(np.clip((e - .02) / .06, 0, 1) * bon[l], 1.2 / pas) * 1.3, 0, 1) * np.clip(n * 2 - 1, 0, 1)


def teintes(A, B, S, at, pas, rebord=None, miroir=None):
    """l'albedo A garde ses grandes masses, sans lumiere ; le detail (taches, pores, plis) et les teintes des levres et des sourcils viennent des photos B, ou elles montrent la peau (S : 0 a 1). La couleur moyenne de la lumiere est retiree. miroir : la fonction de topologie.py (lance comme programme, ce module est charge deux fois : l'autre copie n'a pas les bons reglages)"""
    from topologie import flou
    a, b = np.log(np.clip(A, 6, 255)), np.log(np.clip(B, 6, 255)); doux = lambda k, mm: np.clip(flou(np.clip(at[k], 0, 1).astype(np.float32), mm / pas) * 1.4 - .2, 0, 1); lv, so = doux('levres', .8), doux('sourcils', 1.5); oeil = (at['yeux'] > .5) & (at['sourcils'] < .1)
    if rebord is not None and oeil.any():                                 # sous l'oeil, a plus de 1,5 mm du bord, la photo est bonne
        from scipy.spatial import cKDTree
        q = np.nonzero(oeil); P = np.stack([at['px'][q], at['py'][q]], 1); d, i = cKDTree(rebord[:, :2]).query(P); n = len(rebord) // 2; yc = np.r_[np.full(n, rebord[:n, 1].mean()), np.full(len(rebord) - n, rebord[n:, 1].mean())]; oeil[q] = ~((d > 1.5) & (P[:, 1] < yc[i]))
    p = (S > .9) & (at['visage'] > .5) & (lv < .05) & (so < .05) & ~oeil
    if p.sum() < 20000: return A
    f = np.clip(flou(S, 2.5 / pas) * 3 - 2, 0, 1) * (1 - np.clip(flou(oeil.astype(np.float32), 1.2 / pas) * 1.6, 0, 1)); q = S * (1 - so) * (1 - lv) * (1 - flou(oeil.astype(np.float32), 1 / pas)); m = flou(q, 5 / pas) + 1e-4; n = flou(q, 14 / pas) + 1e-5      # la peau d'a cote, sans poils ni levres
    k = np.clip(m / .25, 0, 1)[..., None]; r = lambda L: (flou(L * q[..., None], 5 / pas) + 1e-4 * L.mean((0, 1))) / m[..., None] * k + (flou(L * q[..., None], 14 / pas) + 1e-5 * L.mean((0, 1))) / n[..., None] * (1 - k)
    h = np.clip(b - r(b), -3, .12)
    if miroir: t = un_cote(h, q, pas, miroir)[..., None]; h = h * (1 - t) + miroir(h) * t
    g = h.mean(-1, keepdims=True); poil = so[..., None] * np.clip((-g - .35) / .5, 0, 1); lv = lv[..., None]; h = (g + (h - g) * (1 - .22 * lv)) * (1 + .18 * lv + .3 * poil)      # un poil sombre ne s'eclaircit pas avec la peau
    d = r(a) + h; d = d * (1 - .6 * poil) + d.mean(-1, keepdims=True) * .6 * poil; return np.exp(np.clip(a * (1 - f[..., None]) + d * f[..., None], 1.5, 5.54))


def ombres(I, w, pas):
    """w : 0 a 1, large bande au bord des photos et sous les cheveux. Une tache plus sombre que la peau autour (ombre d'une meche) s'eclaircit ; les nuances legeres restent"""
    from topologie import flou
    L = np.log(np.clip(I, 4, 255)); d = np.minimum(flou(L, 3 / pas) - flou(L, 34 / pas) + .02, 0); L = L - .9 * (d.mean(-1, keepdims=True) * .6 + d * .4) * w[..., None]; d = np.minimum(flou(L, .4 / pas) - flou(L, 8 / pas) + .04, 0); return np.exp(L - .85 * d * w[..., None])


def lisiere(I, w, pas):
    """w : 0 a 1, bord des photos et lisiere des cheveux. Les meches et les traces sombres s'y fondent dans la peau ; le grain leger reste"""
    from topologie import flou
    L = np.log(np.clip(I, 4, 255)); a, b = flou(L, 1.6 / pas), flou(L, 7 / pas); return I * (1 - w[..., None]) + np.exp(np.maximum(a, b - .03) + np.clip(L - a, -.025, .03)) * w[..., None]


def reflets(I, k, at, pas, mince):
    """roughness et specular dans des valeurs de peau (roughness vers .45, specular .35), sans zones decoupees ; I en 0 a 255"""
    from topologie import flou
    v = at['visage'] > .5; m = float(np.median(I[v])) if v.any() else float(np.median(I)); g = flou(I, 4 / pas); f = np.clip(I - g, -10, 10); lv = flou(np.clip(at['levres'], 0, 1), 1.8 / pas); lv = np.clip(lv * 2 - .9, 0, 1); front = flou(np.clip(at['nez'], 0, 1), 4 / pas)
    return (.5 * m + 58 if k == 'roughness' else 89.) + 14 * np.tanh((g - m) / 35) * (1 - lv) + f * (1 - lv) + (lv * -14 - front * 6 if k == 'roughness' else lv * 9 + front * 4)


def oreilles(I, o, pas, rnd):
    """les oreilles sont plus rouges que le visage, surtout au bord"""
    import cv2; from topologie import flou
    n = 2 * int(2.5 / pas) + 1; o = flou(cv2.erode((o > .5).astype(np.float32), np.ones((n, n))), 2.5 / pas); v = np.clip(1 + flou(rnd.standard_normal(o.shape).astype(np.float32), 5 / pas) * 5 / pas * 3.5 * .12, .7, 1.3); return I * np.exp((o * v)[..., None] * np.array([.01, -.12, -.10], np.float32))


def cou(I, loin, teint, pas, rnd, clair=.5):
    """loin : 0 a 1, peau du cou et des oreilles que les photos ne montrent pas. Les traits et l'ombre de la machoire laisses par le moteur s'effacent ; le teint va vers celui du visage (teint : poids 0 a 1 des texels de peau surs), les grandes variations restent"""
    from topologie import flou
    b = lambda mm: flou(rnd.standard_normal(loin.shape).astype(np.float32), mm / pas) * (mm / pas) * 3.5
    if (loin > .5).sum() < 100: return I
    L = np.log(np.clip(I, 4, 255)); n = loin[..., None]; bas = flou(L, 14); G = np.stack([np.median(bas[loin > .5][:: 50, c]) for c in range(3)]); v = L[teint > .9][:: 50]; H = G if len(v) < 100 else G * .4 + (np.median(v, 0) - .03) * .6; doux = H + (flou(L, 45) - G) * (1 - clair) + (.012 * b(7) + .012 * b(2) + .010 * b(.5))[..., None] * np.array([.6, 1, 1.1], np.float32); fin = np.clip(L - flou(L, 3), -.02, .02); return np.exp(L * (1 - n) + (doux + fin) * n)


def poils_ras(C, sens, rnd, longueur=14):
    """petits traits couches dans le sens des poils, 0 a 1 ; sens : x vers la droite, y vers le haut, en unites d'UV"""
    import cv2; from topologie import flou
    p = (rnd.rand(C, C) > .988).astype(np.float32); p = flou(p, .8); y, x = np.mgrid[:C, :C].astype(np.float32); s = np.zeros((C, C), np.float32); n = 7
    for k in map(float, np.linspace(-.5, .5, n)): s += cv2.remap(p, (x + sens[..., 0] * k * longueur).astype(np.float32), (y - sens[..., 1] * k * longueur).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return np.clip(s / max(float(np.percentile(s, 99.3)), 1e-6), 0, 1)


def crane(I, cuir, cheveux, sens, pas, rnd, racines=True):
    """le cuir chevelu garde le teint de la peau, un peu plus gris ; les poils ras se clairsement vers la lisiere, sans bord net"""
    import cv2; from topologie import flou
    C = len(cuir); b = lambda mm: flou(rnd.standard_normal((C, C)).astype(np.float32), mm / pas) * (mm / pas) * 3.5; m = cv2.erode((cuir > .5).astype(np.uint8), np.ones((3, 3))).astype(np.float32); c = flou(m, 11 / pas); c = np.clip((c - .45) * 2, 0, 1); c = c * c * (3 - 2 * c); c = np.clip(c + (.16 * b(2.5) + .22 * b(.7)) * 2 * c * (1 - c), 0, 1); c = flou(c, .5 / pas); g = c[..., None]
    if not (cuir > .5).any(): return I
    gris = I.mean(-1, keepdims=True); I = I * (1 - .3 * g) + gris * .3 * g; I = I * np.exp(-(.07 + .02 * b(5))[..., None] * g)
    if not racines or cheveux is None: return I
    t = poils_ras(C, sens, rnd); t = np.clip(t - (1 - c) * .9, 0, 1) * np.clip(c * 1.6, 0, 1); k = (.13 * c * np.clip(1 + .15 * b(6), .6, 1.4) + .42 * t)[..., None]; return I * (1 - k) + np.clip(np.array(cheveux, np.float32), 12, 140) * k


def sous_peau(I, at, minces, pas, dessous):
    """couleur de la lumiere a trois profondeurs, deduite de l'albedo et de l'anatomie : pres de la surface (grise, nette), derme (jaune, bleutee sous les yeux), profonde (rouge, floue, surtout la ou la peau est mince). Pas une mesure"""
    from topologie import flou
    L = lambda s: flou(I, s / pas) if s else I
    g = lambda J: J.mean(-1, keepdims=True); f = lambda J, sat, t: np.clip(g(J) + (J - g(J)) * sat, 0, 255) * np.array(t, np.float32); lv = np.clip(at['levres'], 0, 1)[..., None]; d, m = dessous[..., None], minces[..., None]
    return {'shallow': f(I, .55, (.72, .72, .74)), 'mid': f(L(.6), 1.25, (1., .82, .56)) * (1 - d * np.array([.3, .12, -.05], np.float32)) * (1 - .15 * lv), 'deep': f(L(2.), 1.2, (.9, .52, .46)) * (1 + m * np.array([.08, -.22, -.2], np.float32)) * (1 - .15 * d) * (1 - lv * np.array([.1, .2, 0], np.float32))}


def cadre(at, marge=.09):
    """carre du visage dans l'image : yeux, sourcils, nez et levres, avec une marge ; (x, y, cote) en texels"""
    m = np.maximum.reduce([at[k] for k in ('yeux', 'sourcils', 'nez', 'levres')]) > .5; C = len(m); y, x = np.nonzero(at['nez'] > .5)
    if not len(x): return None
    cx, cy = np.median(x), np.median(y); y, x = np.nonzero(m); k = np.hypot(x - cx, y - cy) < .33 * C; x, y = x[k], y[k]      # les globes des yeux sont ranges ailleurs dans l'UV
    a, b, c, d = x.min(), x.max(), y.min(), y.max(); n = int(min(C, max(b - a, d - c) * (1 + 2 * marge))); return int(np.clip((a + b - n) // 2, 0, C - n)), int(np.clip((c + d - n) // 2, 0, C - n)), n


def micro(N, pas, calme, rnd):
    """relief genere, trop fin pour la carte entiere : petites cellules de .22 mm ; en mm"""
    from relief_peau import reseau; from topologie import flou
    a = flou(rnd.standard_normal((N, N)).astype(np.float32), 2 / pas) * (2 / pas) * 3.5; F = reseau(N, max(3., .22 / pas), a, np.full((N, N), 1.25, np.float32), 5); return (-.007 * np.exp(-(F[1] - F[0]) / .2) + .003 * flou(rnd.standard_normal((N, N)).astype(np.float32), 1.2) * 4) * calme


def gros_plan(D, q, N, pas, albedo, taches, m, haut, nor, rough, calme, rnd, ecrit):
    """cartes du visage seul, dans un UV serre : uv_visage = (uv - origine) / cote. La couleur et les taches sont agrandies ; le relief le plus fin est genere a la taille finale"""
    import cv2; import relief_peau as P; from topologie import flou
    x, y, n = q; f = lambda I: cv2.resize(I[y:y + n, x:x + n], (N, N), interpolation=cv2.INTER_LANCZOS4 if n < N else cv2.INTER_AREA); p = pas * n / N; h = micro(N, p, np.clip(f(calme), 0, 1), rnd); A = f(albedo) * np.exp(np.clip(h / .01, -1.5, .5) * .02)[..., None]; w = np.clip(f(m), 0, 1); w = np.clip((w - .5) * 1.4 + .5, 0, 1); T = f(taches)
    png = lambda k, I: ecrit.submit(cv2.imwrite, str(D / f'visage_{k}.png'), I, [cv2.IMWRITE_PNG_COMPRESSION, 3]); oc = lambda I: np.clip(I, 0, 255).round().astype(np.uint8); gx, gy = P.pentes(h, np.full((N, N), p, np.float32)); V = f(nor); V[..., 0] -= gx * V[..., 2]; V[..., 1] += gy * V[..., 2]; V /= np.maximum(np.linalg.norm(V, axis=-1, keepdims=True), 1e-6)
    png('albedo', oc(A)[..., ::-1]); png('taches', np.dstack([oc(T)[..., ::-1], oc(w * 255)])); png('normal', oc((V * .5 + .5) * 255)[..., ::-1]); png('displacement', P.deplacement(f(haut) + h)); png('roughness', oc(np.clip(f(rough) - h / .01 * 6, 25, 245)))
    return {'x': x / len(albedo), 'y': y / len(albedo), 'cote': n / len(albedo), 'texture': N, 'mm_par_pixel': round(float(p), 4)}

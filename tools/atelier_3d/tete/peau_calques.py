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

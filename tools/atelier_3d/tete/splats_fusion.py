"""Deux nuages reunis : la tete complete de l'un (FaceLift, FlexAvatar, MATCH), le visage de l'autre (SHARP, Sapiens2). worker, -I.
usage : splats_fusion.py <dossier tete> <base.ply> <visage.ply> <sortie.ply> [options json]        fusion ecrite
        splats_fusion.py direct <dossier tete> <base.ply> <visage.ply> [options json]              ingredients pour la page : <tete>/studio/fusion.bin et fusion.json
remplacer : le visage du second nuage prend la place, son bord est amene en douceur sur la tete complete. adapter : les points du premier restent, ils sont deplaces vers la forme du second (avant-arriere et de cote).
Les deux nuages sont deja dans la camera de la photo principale. prepare() fait les calculs lourds une fois ; applique() dose tout point par point et a sa copie exacte dans fusion.js : la page montre ce que le fichier contiendra.
Le degrade W va de 0 (tete complete) a 1 (autre moteur) : distance au bord, largeur, decalage, douceur, dose par zone, puis masque peint (image alpha dans le cadre de la photo, 128 = neutre)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)))
import json, os, sys
from pathlib import Path
import numpy as np
PEAU, CHEVEUX = (2, 3, 24, 25, 26, 27, 28), 4; SH0 = .28209479177387814


def lit(f):
    from plyfile import PlyData
    e = PlyData.read(str(f))['vertex']; g = lambda *k: np.stack([np.asarray(e[x], np.float64) for x in k], 1); q = g('rot_0', 'rot_1', 'rot_2', 'rot_3')
    return {'P': g('x', 'y', 'z'), 'c': np.clip(g('f_dc_0', 'f_dc_1', 'f_dc_2') * SH0 + .5, 0, 1), 'o': 1 / (1 + np.exp(-g('opacity')[:, 0])), 's': np.exp(g('scale_0', 'scale_1', 'scale_2')), 'q': q / np.linalg.norm(q, axis=1, keepdims=True)}


def zone(seg, alpha, px, cheveux=False):
    """distance signee au bord, en pixels (positive dedans) ; le morceau principal seulement, trous (sourcils, narines) bouches sur `px`"""
    import cv2
    m = np.isin(seg, PEAU + ((CHEVEUX,) if cheveux else ())) & (alpha > .5); k = max(3, int(px / 3) | 1); m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, l, s, _ = cv2.connectedComponentsWithStats(m)
    if n < 2: raise ValueError('visage introuvable sur la photo principale')
    m = np.pad((l == 1 + s[1:, 4].argmax()).astype(np.uint8), 1); return (cv2.distanceTransform(m, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - m, cv2.DIST_L2, 5))[1:-1, 1:-1]


def flou(x, m, s):
    """moyenne locale de x la ou m, etendue autour ; calcul en petit pour les grands rayons"""
    import cv2
    h, l = m.shape; k = max(1, int(s / 6)); t = (max(l // k, 1), max(h // k, 1)); a = x if x.ndim == 3 else x[..., None]; p = cv2.resize(m.astype(np.float32), t, interpolation=cv2.INTER_AREA); b = cv2.resize((a * m[..., None]).astype(np.float32), t, interpolation=cv2.INTER_AREA).reshape(*p.shape, -1)
    g = lambda y, e: cv2.GaussianBlur(y, (0, 0), e / k).reshape(*p.shape, -1); n = np.zeros_like(b); r = np.zeros(p.shape, np.float32)
    for e in (s, 3 * s, 9 * s): w = g(p, e)[..., 0]; f = (1 - r) * np.clip(w * 5, 0, 1); n += f[..., None] * g(b, e) / np.maximum(w, 1e-4)[..., None]; r += f
    o = cv2.resize(n / np.maximum(r, 1e-3)[..., None], (l, h), interpolation=cv2.INTER_LINEAR); return o if x.ndim == 3 else o.reshape(h, l)


def de_face(z, m, K, s):
    """1 ou la surface regarde la photo, 0 ou elle est vue de biais : la, le nuage du visage est etire et tache"""
    z = flou(z, m, s); y, x = np.mgrid[:z.shape[0], :z.shape[1]]; P = np.stack([(x - K[0, 2]) / K[0, 0] * z, (y - K[1, 2]) / K[0, 0] * z, z], -1); n = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)); c = np.abs((n * P).sum(-1)) / (np.linalg.norm(n, axis=-1) * np.linalg.norm(P, axis=-1) + 1e-12)
    return np.clip((flou(c.astype(np.float32), m, s) - .3) / .3, 0, 1)


def poids_image(uv, faces, w, h, l):
    """{zone: image 0..1} : les zones de la tete FLAME vues sur la photo. uv : sommets sur la photo ; w : {zone: poids par sommet}"""
    from scipy.interpolate import LinearNDInterpolator; import cv2
    a, b, c = (uv[faces[:, k]] for k in range(3)); s = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); s *= np.sign(np.median(s[w['nez'][faces].min(1) > .5])); i = np.unique(faces[s > 0])      # faces tournees vers la photo, comme le nez
    y, x = np.mgrid[:h:4, :l:4]; v = np.nan_to_num(LinearNDInterpolator(uv[i], np.stack([w[z][i] for z in w], 1))(np.stack([x, y], -1).astype(float))).astype(np.float32)
    return {z: np.clip(cv2.resize(v[..., k], (l, h), interpolation=cv2.INTER_LINEAR), 0, 1) for k, z in enumerate(w)}


CHAMPS = (('P', 3), ('D', 3), ('s', 1), ('a', 1), ('z', 8), ('px', 2), ('o', 1), ('e', 3), ('q', 4), ('c', 3), ('G', 3), ('t', 1), ('p', 1), ('e0', 1), ('dz', 1), ('vu', 1), ('R', 3))      # par point ; ordre du fichier lu par fusion.js
ZONES = ('front', 'yeux', 'nez', 'pommettes', 'joues', 'levres', 'machoire', 'menton')
DEPART = {'mode': 'remplacer', 'raccord_mm': 20, 'decalage_mm': 0, 'douceur': 0, 'relief': 100, 'couleur': 100, **{f'z_{z}': 100 for z in ZONES}}


def etirement(z, G, q):
    """(e, plan (a, b, c), pixels gardes, reste moyen) : z = e x relief de G + a x + b y + c sur les pixels q ; x et y en fraction du grand cote. None : trop peu de pixels"""
    if q.sum() < 500: return None
    r = np.hypot(*np.gradient(np.where(np.isfinite(G), G, 0.))); q = q & (r <= np.percentile(r[q], 85)); h, l = z.shape; y, x = np.mgrid[:h, :l] / max(h, l); M = np.stack([G[q] - np.median(G[q]), x[q], y[q], np.ones(q.sum())], 1); Z = z[q]; k = np.ones(len(Z), bool)      # au bord, un pixel d'ecart vaut des centimetres
    for _ in range(8): p = np.linalg.lstsq(M[k], Z[k], rcond=None)[0]; e = np.abs(Z - M @ p); k = e < 2.5 * np.median(e) + 1e-4
    return float(p[0]), p[1:], float(k.mean()), float(e[k].mean())


def prepare(B, V, bord, wz, K, vue, choix=None):
    """choix : distance au bord d'une partie du visage seulement ; les mesures se font toujours sur tout le recouvrement (bord). B base, V visage (dicts de lit) ; bord : distance signee au bord de la zone, en pixels ; wz : {zone: image} ; vue(nuage) -> (couleur, profondeur, opacite) vues de la photo. Retour : deux tables de CHAMPS"""
    import cv2; from scipy.ndimage import map_coordinates; from scipy.spatial import cKDTree
    h, l = bord.shape; f = K[0, 0]; cb, zb, ab = vue(B); cv, zv, av = vue(V); ok = (ab > .8) & (av > .8) & (bord > 0)
    if ok.sum() < 500: raise ValueError('les deux nuages ne se recouvrent pas sur le visage')
    r = float(np.median(zb[ok] / zv[ok])); V = {**V, 'P': V['P'] * r, 's': V['s'] * r}; zv = zv * r; mm = f / float(np.median(zv[ok])) / 1000; q, pente = None, 1.
    if choix is not None:                                                 # une seule partie : son relief est pose sur la base au bord de la zone, pas en moyenne sur le visage
        t = etirement(zv, zb, ok); m0 = float(np.median(zv[ok])); y, x = np.mgrid[:h, :l] / max(h, l); plan, but = (lambda x, y: m0 + 0 * x), m0
        if t and t[0] > .3 and t[2] > .5 and t[3] / t[0] < .004:         # un moteur qui etire ou penche la profondeur est ramene a celle de la base ; le reste se juge a l'echelle de la base
            pente, but = float(np.clip(1 / t[0], .35, 1.5)), float(np.median(zb[ok])); plan = lambda x, y: t[1][0] * x + t[1][1] * y + t[1][2]
        else:                                                             # les deux formes different trop : seulement la meme amplitude
            a, b = zv[ok] - m0, zb[ok] - m0; k = np.abs(a - b) < .04; pente = float(np.clip(b[k].std() / a[k].std(), .5, 1.5)) if k.sum() > 500 and a[k].std() > .003 else 1.
        zv = np.where(ok, but + (zv - plan(x, y)) * pente, zv); z0 = V['P'][:, 2]; p = plan(*((V['P'][:, :2] / z0[:, None] * f + K[:2, 2]) / max(h, l)).T); m = np.where(np.abs(z0 - p) < .15, (but + (z0 - p) * pente) / np.maximum(z0, 1e-6), 1.); V = {**V, 'P': V['P'] * m[:, None], 's': V['s'] * m[:, None]}
        x = np.where(ok, zb / np.maximum(zv, 1e-6), 1.); g = ok & (np.abs(choix) < 3 * mm) & (np.abs(x - 1) < .05)
        if g.sum() > 50: L = [(cv2.GaussianBlur(np.where(g, x, 0).astype(np.float32), (0, 0), s * mm), cv2.GaussianBlur(g.astype(np.float32), (0, 0), s * mm), p) for s, p in ((3, 1.), (10, .05), (30, .002), (80, 1e-4))]; q = sum(a * p for a, b, p in L) / np.maximum(sum(b * p for a, b, p in L), 1e-12); q = np.where(sum(b * p for a, b, p in L) > 1e-9, q, 1.).astype(np.float32)
    if q is not None:
        a = V['P'][:, :2] / V['P'][:, 2:] * f + K[:2, 2]; m = map_coordinates(q, [a[:, 1], a[:, 0]], order=1, mode='nearest'); V = {**V, 'P': V['P'] * m[:, None], 's': V['s'] * m[:, None]}; zv = zv * q
    A = de_face(zv, ok, K, 4 * mm)
    # remplacer : ecart au bord, etendu en douceur
    ecart = np.where(ok, zb - zv, 0); g = ok & (np.abs(ecart - np.median(ecart[ok])) < .02); d = flou(ecart, g, 6 * mm)
    # adapter : glissement de cote par comparaison des images (yeux sur yeux, bouche sur bouche), puis deplacement en 3D
    def gris(c): x = (c @ [.299, .587, .114]).astype(np.float32); x = x - flou(x, ok, 12 * mm); return np.uint8(np.clip(128 + 45 * x / (x[ok].std() + 1e-6), 0, 255) * ok + 128 * ~ok)
    F = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(gris(cb), gris(cv), None); n = np.linalg.norm(F, axis=2); F = flou(F * np.minimum(1, 5 * mm / np.maximum(n, 1e-6))[..., None], ok, 2.5 * mm)
    y, x = np.mgrid[:h, :l].astype(np.float32); u, v = x + F[..., 0], y + F[..., 1]; plein = cv2.remap(ok.astype(np.float32), u, v, cv2.INTER_LINEAR) > .99; zc = np.where(plein, cv2.remap(zv.astype(np.float32), u, v, cv2.INTER_LINEAR), zb); g2 = ok & plein & (np.abs(zc - zb) < .02)
    X = lambda a, b, z: np.stack([(a - K[0, 2]) / f * z, (b - K[1, 2]) / f * z, z], -1); D = flou(np.where(g2[..., None], X(u, v, zc) - X(x, y, zb), 0), g2, 3 * mm); D *= np.minimum(1, .012 / np.maximum(np.linalg.norm(D, axis=2), 1e-9))[..., None]
    G = np.clip((flou(cv, ok, 8 * mm) + .02) / (flou(cb, ok, 8 * mm) + .02), .6, 1.6); S = {}
    for nom, N in (('base', B), ('visage', V)):
        P = N['P']; q = P[:, :2] / P[:, 2:] * f + K[:2, 2]; dans = np.all((q >= 0) & (q <= [l - 1, h - 1]), 1) & (P[:, 2] > 0); c = lambda I: np.stack([map_coordinates(np.asarray(i, np.float32), [q[:, 1], q[:, 0]], order=1, mode='nearest') for i in np.moveaxis(np.asarray(I).reshape(h, l, -1), -1, 0)], 1); un = lambda I: c(I)[:, 0]
        T = {'P': P, 's': np.where(dans, un(bord if choix is None else choix) / mm, -99.), 'a': un(A) * dans, 'z': c(np.stack([wz[z] for z in ZONES], -1)) if wz else np.zeros((len(P), 8)), 'px': q / [l, h] * dans[:, None] + 2. * ~dans[:, None], 'o': N['o'], 'e': N['s'], 'q': N['q'], 'c': N['c'], 'dz': un(d)}
        T['R'] = P / P[:, 2:] * T['dz'][:, None]; vu = dans & (un(av) > .5)
        if nom == 'base': T |= {'D': c(D), 'G': c(G), 'p': np.clip((.035 - np.abs(P[:, 2] - un(zb))) / .025, 0, 1) * dans * (un(ab) > .5), 'e0': P[:, 2] - un(zv), 'vu': vu}
        else: vu &= np.abs(P[:, 2] - un(zv)) < .02; T |= {'D': T['R'], 'G': np.ones((len(P), 3)), 'p': vu, 'e0': np.zeros(len(P)), 'vu': vu}
        S[nom] = T
    w = degrade(S['visage'], DEPART, None) * S['visage']['vu']; b = V['P'][(w > .02) & (w < .6)]; b = b[:: max(1, len(b) // 20000)]; S['visage']['t'] = np.zeros(len(V['P'])); S['base']['t'] = np.exp(-(cKDTree(b).query(B['P'], workers=-1)[0] / (.045 if choix is None else .012)) ** 2) if len(b) else np.zeros(len(B['P']))
    if choix is None and (S['visage']['s'] > -25).any(): k = S['visage']['s'] > -25; S['visage'] = {x: np.asarray(y)[k] for x, y in S['visage'].items()}      # le reste du second nuage ne sert jamais
    return S, {'echelle': round(r, 4), 'amplitude': round(pente, 3), 'px_mm': round(mm, 3), 'raccord_avant_mm': round(float(np.median(np.abs(ecart[g]))) * 1000, 2), 'ecart_couleur': round(float(np.abs(cb - cv)[ok].mean()) * 255, 1)}


def degrade(T, o, masque):
    """W par point, 0 a 1. Meme calcul dans fusion.js"""
    t = np.clip((T['s'] - o['decalage_mm']) / max(o['raccord_mm'], .5), 0, 1); d = o['douceur'] / 100; t = t * (1 - d) + t * t * (3 - 2 * t) * d
    W = t * T['a'] * np.clip(1 - sum(T['z'][:, i] * (1 - o[f'z_{z}'] / 100) for i, z in enumerate(ZONES)), 0, 1)
    if masque is not None:
        h, l = masque.shape; i = np.floor(T['px'] * [l, h]).astype(int); dans = np.all((i >= 0) & (i < [l, h]), 1); i = np.clip(i, 0, [l - 1, h - 1]); m = np.where(dans, (masque[i[:, 1], i[:, 0]].astype(np.float64) - 128) / 127, 0); W = np.where(m < 0, W * (1 + np.maximum(m, -1)), W + (1 - W) * np.minimum(m, 1))
    return W


def applique(S, o, masque=None):
    """{P, c, o, s, q} : les deux nuages doses. Meme calcul dans fusion.js"""
    o = {**DEPART, **o}; B, V = S['base'], S['visage']; w, wv = degrade(B, o, masque), degrade(V, o, masque); r, k = o['relief'] / 100, o['couleur'] / 100
    if o['mode'] == 'adapter':
        p = B['p'] * w; return {'P': B['P'] + B['D'] * (p * r)[:, None], 'c': np.clip(B['c'] * (1 + (B['G'] - 1) * (p * k)[:, None]), 0, 1), 'o': B['o'], 's': B['e'], 'q': B['q']}
    g, gv = ((1 - x) ** 2 * (1 + 2 * x) for x in (w, wv)); a = B['p'] * (1 - g); e = B['e0'] - B['dz'] * r * (g + a); retire = np.clip(2 * w - 1, 0, 1) * ((e > -.03) & (e < .022)) * B['vu']      # dans la bande de raccord les deux surfaces vont l'une vers l'autre : g part de la base et finit sur le visage, sans marche ni pli. La base s'efface seulement quand le visage est deja plein ; au dela, l'interieur et l'arriere restent
    N = [{'P': B['P'] - B['R'] * (r * a)[:, None], 'c': np.clip(B['c'] * (1 + (B['G'] - 1) * (B['t'] * k)[:, None]), 0, 1), 'o': B['o'] * (1 - retire), 's': B['e'], 'q': B['q']},
         {'P': V['P'] + V['D'] * (r * gv)[:, None], 'c': V['c'], 'o': V['o'] * np.clip(2 * wv, 0, 1) * V['vu'], 's': V['e'], 'q': V['q']}]
    N = [{x: y[n['o'] > .004] for x, y in n.items()} for n in N]; return {x: np.concatenate([n[x] for n in N]) for x in 'Pcosq'}


def rendu(K, l, h, reduit=1):
    """fonction vue : couleur, profondeur, opacite d'un nuage, en numpy"""
    import gsplat_env, torch
    from gsplat import rasterization
    k = np.array(K, np.float32); k[:2] /= reduit; t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda(); E = torch.eye(4).cuda()[None]
    def vue(N):
        with torch.no_grad(): x, a, _ = rasterization(t(N['P']), t(N['q']), t(N['s']), t(N['o']), t(N['c']), E, t(k)[None], l // reduit, h // reduit, near_plane=.01, packed=False, render_mode='RGB+ED')
        return x[0, ..., :3].cpu().numpy(), x[0, ..., 3].cpu().numpy(), a[0, ..., 0].cpu().numpy()
    return vue


def lit_masque(R, f=None):
    """f : masque d'un calque ; vide = aucun ; None = celui de l'ecran de fusion"""
    if f == '': return None
    f = Path(f or Path(R) / 'studio/fusion_masque.png')
    if not f.is_file(): return None
    import cv2; return cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_GRAYSCALE)


def ingredients(R, base, visage, o):
    from flame_outils import F as FACES, idx; from studio_serveur import repere; from formes import poids_zones; import cv2
    raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; S = np.load(raw / pr / 'sapiens_raw_0.npz'); c = np.load(raw / pr / 'cam_tete.npz'); K = c['K'].astype(np.float64).copy(); K[:2, 2] -= S['crop_xy']
    seg, al = S['seg'], S['alpha'].astype(np.float32); u = (max(1, round(max(seg.shape) / 1600))); h, l = seg.shape[0] // u, seg.shape[1] // u; seg, al = cv2.resize(seg, (l, h), interpolation=cv2.INTER_NEAREST), cv2.resize(al, (l, h), interpolation=cv2.INTER_AREA); K[:2] /= u
    vue = rendu(K, l, h); px = .012 * K[0, 0] / float(np.median(c['Xc'][:, 2]))
    if o.get('zone') == 'peinte': bord = np.full((h, l), 1e3)                 # tout le recouvrement est disponible, le pinceau decide
    else: bord = zone(seg, al, px, o.get('zone') == 'visage et cheveux')
    X0 = np.load(raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X0); w = poids_zones((X0 - o0) @ R0); w['yeux'][np.r_[idx('left_eyeball'), idx('right_eyeball')]] = 1; t = sum(w.values()); w = {k: np.where(t > 0, w[k] / np.maximum(t, 1e-9), 0) for k in ZONES}      # les globes suivent les paupieres
    T, st = prepare(lit(base), lit(visage), bord, poids_image((c['uv'].astype(np.float64) - S['crop_xy']) / u, FACES, w, h, l), K, vue)
    if o.get('zone') == 'peinte':
        for x in T.values(): x['s'] = np.full(len(x['s']), -99.)
    return T, st, repere(c['Xc'].astype(np.float64)), (l, h)


def principal(R, base, visage, sortie, o):
    from calage_rayons import ecrire_ply
    T, st, _, _ = ingredients(R, base, visage, o); N = applique(T, o, lit_masque(R, o.get('masque'))); ecrire_ply(sortie, N['P'], N['c'], N['o'], N['s'], N['q']); print('OK fusion', json.dumps({**st, 'points': len(N['P'])})); return st


def direct(R, base, visage, o):
    """ingredients dans le repere de la tete (celui du studio), un flottant par valeur"""
    T, st, (o0, R0), taille = ingredients(R, base, visage, o); from scipy.spatial.transform import Rotation; O = R / 'studio'; Q = Rotation.from_matrix(R0.T); j = {}
    with open(O / 'fusion.bin.partiel', 'wb') as f:
        for n in ('base', 'visage'):
            t = T[n]; q = (Q * Rotation.from_quat(t['q'][:, [1, 2, 3, 0]])).as_quat(); t = {**t, 'P': (t['P'] - o0) @ R0, 'D': t['D'] @ R0, 'R': t['R'] @ R0, 'q': q}; np.concatenate([np.asarray(t[k], np.float32).reshape(len(q), d) for k, d in CHAMPS], 1).tofile(f); j[n] = len(q)      # quaternion x, y, z, w
    os.replace(O / 'fusion.bin.partiel', O / 'fusion.bin'); (O / 'fusion.json').write_text(json.dumps({**j, 'champs': CHAMPS, 'cadre': taille, 'options': {k: o.get(k) for k in ('base', 'visage', 'zone')}, **st})); print('OK direct', json.dumps(j))


if __name__ == '__main__':
    A = sys.argv[1:]; vif = A[0] == 'direct'; A = A[1:] if vif else A; n = 3 if vif else 4; o = json.loads(A[n]) if len(A) > n else {}
    try: direct(Path(A[0]), A[1], A[2], o) if vif else principal(Path(A[0]), A[1], A[2], A[3], o)
    except ValueError as e: sys.exit(f'Fusion : {e}')

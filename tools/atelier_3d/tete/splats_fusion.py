"""Deux nuages reunis : la tete complete de l'un (FaceLift, FlexAvatar, MATCH), le visage de l'autre (SHARP, Sapiens2). worker, -I.
usage : splats_fusion.py <dossier tete> <base.ply> <visage.ply> <sortie.ply> [options json]
options : {"mode": "remplacer" | "adapter", "zone": "visage" | "visage et cheveux", "raccord_mm": 12, "couleur": true, "relief": true, "z_nez": 0..100 (une dose par zone du visage)}
remplacer : le visage du second nuage prend la place. adapter : les points du premier restent, ils sont deplaces vers la forme du second (avant-arriere et de cote), zone par zone.
Les deux nuages sont deja dans la camera de la photo principale. Le visage garde sa forme : seul son bord est amene, en douceur, sur la tete complete ; la base est retiree dessous.
La couleur de la base est rapprochee de celle du visage pres du raccord, de moins en moins en s'eloignant. Le contour vient des zones Sapiens2 de la photo."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)))
import json, sys
from pathlib import Path
import numpy as np
PEAU, CHEVEUX = (2, 3, 24, 25, 26, 27, 28), 4; SH0 = .28209479177387814


def lit(f):
    from plyfile import PlyData
    e = PlyData.read(str(f))['vertex']; g = lambda *k: np.stack([np.asarray(e[x], np.float64) for x in k], 1); q = g('rot_0', 'rot_1', 'rot_2', 'rot_3')
    return {'P': g('x', 'y', 'z'), 'c': np.clip(g('f_dc_0', 'f_dc_1', 'f_dc_2') * SH0 + .5, 0, 1), 'o': 1 / (1 + np.exp(-g('opacity')[:, 0])), 's': np.exp(g('scale_0', 'scale_1', 'scale_2')), 'q': q / np.linalg.norm(q, axis=1, keepdims=True)}


def zone(seg, alpha, px, cheveux=False):
    """poids 0 au bord, 1 a l'interieur, sur `px` pixels ; le morceau principal seulement, trous (sourcils, narines) bouches"""
    import cv2
    m = np.isin(seg, PEAU + ((CHEVEUX,) if cheveux else ())) & (alpha > .5); k = max(3, int(px / 3) | 1); m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, l, s, _ = cv2.connectedComponentsWithStats(m)
    if n < 2: raise ValueError('visage introuvable sur la photo principale')
    m = (l == 1 + s[1:, 4].argmax()).astype(np.uint8); return np.clip(cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 5)[1:-1, 1:-1] / px, 0, 1)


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


def fusionne(B, V, W, K, vue, o):
    """B base, V visage (dicts de lit) ; W poids de zone (image recadree) ; K camera de ce recadrage ; vue(nuage) -> (couleur, profondeur, opacite) vues de la photo"""
    h, l = W.shape; f = K[0, 0]; opt = {'raccord_mm': 12., 'couleur': True, 'relief': True, **o}
    pix = lambda P: (np.clip((P[:, :2] / P[:, 2:] * f + K[:2, 2]), 0, [l - 1, h - 1]).astype(int), np.all((P[:, :2] / P[:, 2:] * f + K[:2, 2] >= 0) & (P[:, :2] / P[:, 2:] * f + K[:2, 2] < [l, h]), 1) & (P[:, 2] > 0))
    cb, zb, ab = vue(B); cv, zv, av = vue(V); ok = (ab > .8) & (av > .8) & (W > 0)
    if ok.sum() < 500: raise ValueError('les deux nuages ne se recouvrent pas sur le visage')
    W = W * de_face(zv, ok, K, .004 * f / np.median(zv[ok])); ok &= W > 0
    # 1. meme distance en gros, puis bord du visage amene sur la base
    r = float(np.median(zb[ok] / zv[ok])); V = {**V, 'P': V['P'] * r, 's': V['s'] * r}; zv = zv * r
    ecart = np.where(ok, zb - zv, 0); saut = np.abs(ecart - np.median(ecart[ok])) < .02; g = ok & saut; d = flou(ecart, g, .006 * f / np.median(zv[ok])) if opt['relief'] else np.zeros_like(W)
    i, dv = pix(V['P']); wv = np.where(dv, W[i[:, 1], i[:, 0]], 0); n = V['P'][:, 2] + d[i[:, 1], i[:, 0]] * (1 - wv) ** 2 * dv; k = n / V['P'][:, 2]; V['P'] = V['P'] * k[:, None]; V['s'] = V['s'] * k[:, None]
    zc = zv + d * (1 - W) ** 2                                            # surface du visage apres raccord
    # 2. chacun son cote : la base s'efface seulement quand le visage est deja plein, donc pas de transparence au milieu
    devant = np.abs(V['P'][:, 2] - np.where(av > .5, zc, np.inf)[i[:, 1], i[:, 0]]) < .02; V['o'] = V['o'] * np.clip(2 * wv, 0, 1) * devant
    j, db = pix(B['P']); wb = np.where(db & (av > .5)[j[:, 1], j[:, 0]], W[j[:, 1], j[:, 0]], 0); e = B['P'][:, 2] - zc[j[:, 1], j[:, 0]]; proche = (e > -.03) & (e < .022)      # au dela : l'interieur et l'arriere de la tete restent
    # 3. couleur
    c = B['c']
    if opt['couleur']:
        b_ = ok & (W < .98); s = .008 * f / np.median(zv[ok]); G = np.clip((flou(cv, b_, s) + .02) / (flou(cb, b_, s) + .02), .6, 1.6); from scipy.spatial import cKDTree
        bord = V['P'][(wv > .02) & (wv < .6) & devant]; bord = bord[:: max(1, len(bord) // 20000)]; dist = cKDTree(bord).query(B['P'], workers=-1)[0]; t = np.exp(-(dist / .045) ** 2)[:, None]; c = np.clip(c * (1 + (G[j[:, 1], j[:, 0]] - 1) * t), 0, 1)
    B = {**B, 'c': c, 'o': B['o'] * np.where(proche, np.clip(2 - 2 * wb, 0, 1), 1)}
    kb, kv = B['o'] > .004, V['o'] > .004; S = {x: np.concatenate([B[x][kb], V[x][kv]]) for x in 'Pcosq'}
    return S, {'base': int(kb.sum()), 'visage': int(kv.sum()), 'base_retiree': int((~kb).sum()), 'echelle': round(r, 4), 'raccord_avant_mm': round(float(np.median(np.abs(ecart[g]))) * 1000, 2), 'ecart_couleur': round(float(np.abs(cb - cv)[ok].mean()) * 255, 1)}


def dose_zones(uv, faces, w, doses, h, l):
    """image 0..1 : dose demandee, passage doux d'une zone a l'autre. uv : tete FLAME sur la photo ; w : {zone: poids par sommet}. Hors des zones (oreilles, cou) : 1"""
    from scipy.interpolate import LinearNDInterpolator
    v = 1 - sum(w[z] * (1 - np.clip(float(d), 0, 100) / 100) for z, d in doses.items())
    if np.allclose(v, 1): return np.ones((h, l))
    a, b, c = (uv[faces[:, k]] for k in range(3)); s = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); s *= np.sign(np.median(s[w['nez'][faces].min(1) > .5])); i = np.unique(faces[s > 0])      # faces tournees vers la photo, comme le nez
    y, x = np.mgrid[:h:4, :l:4]; import cv2
    return np.clip(cv2.resize(np.nan_to_num(LinearNDInterpolator(uv[i], v[i])(np.stack([x, y], -1).astype(float)), nan=1.).astype(np.float32), (l, h), interpolation=cv2.INTER_LINEAR), 0, 1)


def adapte(B, V, W, K, vue, o):
    """deplace les points de B vers la surface de V. Le glissement de cote vient de la comparaison des deux images (yeux sur yeux, bouche sur bouche)"""
    import cv2
    h, l = W.shape; f = K[0, 0]; cb, zb, ab = vue(B); cv, zv, av = vue(V); ok = (ab > .8) & (av > .8) & (W > 0)
    if ok.sum() < 500: raise ValueError('les deux nuages ne se recouvrent pas sur le visage')
    z0 = float(np.median(zv[ok])); mm = f / z0 / 1000; W = W * de_face(zv, ok, K, 4 * mm); zv = zv * float(np.median(zb[ok] / zv[ok]))
    def gris(c): g = (c @ [.299, .587, .114]).astype(np.float32); d = g - flou(g, ok, 12 * mm); return np.uint8(np.clip(128 + 45 * d / (d[ok].std() + 1e-6), 0, 255) * ok + 128 * ~ok)
    F = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(gris(cb), gris(cv), None); n = np.linalg.norm(F, axis=2); F = flou(F * np.minimum(1, 5 * mm / np.maximum(n, 1e-6))[..., None], ok, 2.5 * mm) if o.get('glisser', True) else np.zeros_like(F)
    y, x = np.mgrid[:h, :l].astype(np.float32); u, v = x + F[..., 0], y + F[..., 1]; plein = cv2.remap(ok.astype(np.float32), u, v, cv2.INTER_LINEAR) > .99; zc = np.where(plein, cv2.remap(zv.astype(np.float32), u, v, cv2.INTER_LINEAR), zb); g = ok & plein & (np.abs(zc - zb) < .02)
    X = lambda a, b, z: np.stack([(a - K[0, 2]) / f * z, (b - K[1, 2]) / f * z, z], -1); D = flou(np.where(g[..., None], X(u, v, zc) - X(x, y, zb), 0), g, 3 * mm); D *= np.minimum(1, .012 / np.maximum(np.linalg.norm(D, axis=2), 1e-9))[..., None]
    q = B['P'][:, :2] / B['P'][:, 2:] * f + K[:2, 2]; dans = np.all((q >= 0) & (q < [l - 1, h - 1]), 1) & (B['P'][:, 2] > 0); from scipy.ndimage import map_coordinates; c = lambda A: np.stack([map_coordinates(a.astype(np.float32), [q[:, 1], q[:, 0]], order=1, mode='nearest') for a in np.moveaxis(A.reshape(h, l, -1), -1, 0)], 1)
    e = np.abs(B['P'][:, 2] - c(zb)[:, 0]); p = c(W)[:, 0] * np.clip((.035 - e) / .025, 0, 1) * dans * (c(ab)[:, 0] > .5); P = B['P'] + c(D) * p[:, None]; coul = B['c']      # la peau et ce qui est juste dessous ; l'arriere ne bouge pas
    if o.get('couleur', True): s = 8 * mm; coul = np.clip(coul * (1 + (c(np.clip((flou(cv, ok, s) + .02) / (flou(cb, ok, s) + .02), .6, 1.6)) - 1) * p[:, None]), 0, 1)
    b = np.linalg.norm(c(D) * p[:, None], axis=1)[p > .2] * 1000
    return {**B, 'P': P, 'c': coul}, {'points': len(P), 'deplaces': int((p > .2).sum()), 'deplacement_mm': round(float(np.median(b)), 2) if len(b) else 0, 'max_mm': round(float(np.percentile(b, 99)), 2) if len(b) else 0}


def rendu(K, l, h, reduit=1):
    """fonction vue : couleur, profondeur, opacite d'un nuage, en numpy"""
    import gsplat_env, torch
    from gsplat import rasterization
    k = np.array(K, np.float32); k[:2] /= reduit; t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda(); E = torch.eye(4).cuda()[None]
    def vue(N):
        with torch.no_grad(): x, a, _ = rasterization(t(N['P']), t(N['q']), t(N['s']), t(N['o']), t(N['c']), E, t(k)[None], l // reduit, h // reduit, near_plane=.01, packed=False, render_mode='RGB+ED')
        return x[0, ..., :3].cpu().numpy(), x[0, ..., 3].cpu().numpy(), a[0, ..., 0].cpu().numpy()
    return vue


def principal(R, base, visage, sortie, o):
    from calage_rayons import ecrire_ply; import cv2
    raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; S = np.load(raw / pr / 'sapiens_raw_0.npz'); c = np.load(raw / pr / 'cam_tete.npz'); K = c['K'].astype(np.float64).copy(); K[:2, 2] -= S['crop_xy']
    seg, al = S['seg'], S['alpha'].astype(np.float32); u = (max(1, round(max(seg.shape) / 1600))); h, l = seg.shape[0] // u, seg.shape[1] // u; seg, al = cv2.resize(seg, (l, h), interpolation=cv2.INTER_NEAREST), cv2.resize(al, (l, h), interpolation=cv2.INTER_AREA); K[:2] /= u
    z = float(np.median(c['Xc'][:, 2])); W = zone(seg, al, float(o.get('raccord_mm', 12)) / 1000 * K[0, 0] / z, o.get('zone') == 'visage et cheveux')
    from formes import poids_zones, ZONES; from flame_outils import F as FACES, idx; from studio_serveur import repere; X0 = np.load(raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X0); V0 = (X0 - o0) @ R0; d = {k: o[f'z_{k}'] for k in ZONES if f'z_{k}' in o}; w = poids_zones(V0); w['yeux'][np.r_[idx('left_eyeball'), idx('right_eyeball')]] = 1; t = sum(w.values()); w = {k: np.where(t > 0, x / np.maximum(t, 1e-9), 0) for k, x in w.items()}      # les globes suivent les paupieres
    if any(float(x) < 100 for x in d.values()): W = W * dose_zones((c['uv'].astype(np.float64) - S['crop_xy']) / u, FACES, w, d, h, l)
    if not W.any(): raise ValueError('toutes les zones sont à 0')
    N, st = (adapte if o.get('mode') == 'adapter' else fusionne)(lit(base), lit(visage), W, K, rendu(K, l, h), o)
    ecrire_ply(sortie, N['P'], N['c'], N['o'], N['s'], N['q']); print('OK fusion', json.dumps(st)); return st


if __name__ == '__main__':
    try: principal(Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], json.loads(sys.argv[5]) if len(sys.argv) > 5 else {})
    except ValueError as e: sys.exit(f'Fusion : {e}')

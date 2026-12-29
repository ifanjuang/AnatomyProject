"""Pile de nuages de la meme photo : une base, puis des calques du bas vers le haut. Chaque calque ne prend que ses zones ; celui du dessus gagne. worker, -I.
usage : splats_pile.py <dossier tete de la base> <base.ply> <sortie.ply> <pile.json>
pile.json : [{fichier, zones, mode, relief, couleur, raccord_mm}], le premier est le plus bas. Zones : « hf:eye:L », vue (hf tete avant, hb tete arriere, bf et bb cou), nom, cote de la personne.
Devant, les zones sont dessinees sur la photo et splats_fusion.py fait le raccord. Derriere, la photo ne voit rien : la coupe se fait dans l'espace, avec un fondu."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)))
import json, re, sys
from pathlib import Path
import numpy as np
import splats_fusion as F
AVANT = ('hair', 'forehead', 'brow', 'eye', 'nose', 'cheekbone', 'cheek', 'lips', 'chin', 'jaw', 'ear', 'neck')
ARRIERE = ('crown', 'back of head', 'nape', 'ear', 'neck')
TETE = [f'hf:{n}:{c}' for n in AVANT[:-1] for c in 'LR'] + [f'hb:{n}:{c}' for n in ARRIERE[:-1] for c in 'LR']; COU = [f'{v}:neck:{c}' for v in ('bf', 'bb') for c in 'LR']; TOUT = TETE + COU
FLAME = {'front': 'forehead', 'yeux': 'eye', 'nez': 'nose', 'pommettes': 'cheekbone', 'joues': 'cheek', 'levres': 'lips', 'machoire': 'jaw', 'menton': 'chin', 'crane': 'hair'}


def lisse(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def sommets(V):
    """{zone: poids par sommet} de la tete au repos, dans son repere ; « gauche » : 1 du cote gauche de la personne"""
    from flame_outils import idx; from formes import poids_zones
    w = poids_zones(V); g = np.r_[idx('left_eyeball'), idx('right_eyeball')]; r = {FLAME[k]: x.copy() for k, x in w.items()}; r['eye'][g] = 1
    for n, k in (('ear', ('left_ear', 'right_ear')), ('neck', ('neck',))): r[n] = np.zeros(len(V)); r[n][np.concatenate([idx(x) for x in k])] = 1
    oeil, large = V[g, 1].mean(), np.abs(V[g, 0]).max(); y, x = V[:, 1] - oeil, np.abs(V[:, 0]); s = (y > .013) & (y < .029) & (x > .008) & (x < large + .014) & (V[:, 2] > 0); s &= r['forehead'] + r['eye'] + r['cheekbone'] + r['nose'] > .3      # sourcil : bande au-dessus de l'oeil
    for k in r: r[k][s] = 0
    r['brow'] = s.astype(float); r['gauche'] = (V[:, 0] > 0).astype(float); r['nez'] = r['nose']; return r


def etiquettes(seg, alpha, im):
    """numero de zone par pixel (AVANT, puis + 100 du cote gauche), -1 hors de la tete ; im : images des poids des sommets"""
    from scipy.ndimage import distance_transform_edt
    P = np.stack([im[n] for n in AVANT]); sur = P.max(0) > .25; lab = np.where(sur, P.argmax(0), -1); dedans = (alpha > .5) & np.isin(seg, (*F.PEAU, F.CHEVEUX))
    if not sur.any(): raise ValueError('visage introuvable sur la photo principale')
    i = distance_transform_edt(lab < 0, return_distances=False, return_indices=True); lab = lab[tuple(i)]; cote = (im['gauche'] > .5)[tuple(i)]      # le reste du masque suit la zone la plus proche
    lab = np.where(seg == F.CHEVEUX, AVANT.index('hair'), lab); return np.where(dedans, lab + 100 * cote, -1)


def bord_choix(lab, visage, zones, demi):
    """distance signee, en pixels : le bord des zones choisies, elargi de la moitie du fondu, sans sortir de la tete"""
    import cv2
    L = [AVANT.index(n) + 100 * (c == 'L') for v, n, c in (z.split(':') for z in zones) if v in ('hf', 'bf')]; m = np.isin(lab, L)
    if not m.any(): return None
    m = np.pad(m.astype(np.uint8), 1); d = (cv2.distanceTransform(m, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - m, cv2.DIST_L2, 5))[1:-1, 1:-1]; return np.minimum(visage, d + demi)


def poids_arriere(X, zones, rep, fondu):
    """0 a 1 par point : zones de l'arriere choisies. X dans le repere de la tete (m) ; les zones voisines se completent, sans couture entre elles"""
    f = max(fondu, .001); s = lambda d: lisse(d / f + .5); x, y, z = X.T; g = s(x); haut, bas, cou = s(y - rep['haut']), s(rep['bas'] - y), s(rep['cou'] - y); o = s(rep['rayon'] - np.minimum(*(np.linalg.norm(X - c, axis=1) for c in rep['oreilles'])))
    m = {'crown': haut, 'back of head': np.clip(1 - haut - bas, 0, 1), 'nape': np.clip(bas - cou, 0, 1), 'neck': cou}; m = {k: v * (1 - o) for k, v in m.items()}; m['ear'] = o; w = np.zeros(len(X))
    for v, n, c in (q.split(':') for q in zones):
        if v in ('hb', 'bb'): w += m[n] * (g if c == 'L' else 1 - g)
    return np.clip(w, 0, 1) * s(rep['plan'] - z) * s(y - rep['fin'])


def reperes(V):
    """hauteurs et plan de coupe, lus sur la tete elle-meme"""
    from flame_outils import idx
    o = [V[idx(k)] for k in ('left_ear', 'right_ear')]; b, c = np.concatenate(o), V[idx('scalp')]; m = V[idx('face')][:, 1].min()
    return {'plan': float(b[:, 2].mean()), 'haut': float(b[:, 1].max() + .45 * (c[:, 1].max() - b[:, 1].max())), 'bas': float(b[:, 1].min()), 'cou': float(m), 'fin': float(m - .06), 'oreilles': [x.mean(0) for x in o], 'rayon': .036}


def coupe(B, V, wb, wv):
    """les deux nuages dans un fondu : la base s'efface quand le calque est deja plein"""
    N = [{**B, 'o': B['o'] * (1 - np.clip(2 * wb - 1, 0, 1))}, {**V, 'o': V['o'] * np.clip(2 * wv, 0, 1)}]; N = [{k: n[k][n['o'] > .004] for k in 'Pcosq'} for n in N]; return {k: np.concatenate([n[k] for n in N]) for k in 'Pcosq'}


def entier(zones): return set(TETE) <= set(zones)


def pose_calque(B, V, c, S):
    """un calque sur le nuage B. S : photo, camera, zones et repere de la tete"""
    f = float(c.get('raccord_mm', 8)); Z = c['zones']; bord = bord_choix(S['lab'], S['bord'], Z, f / 2 * S['px_mm']); o = {'mode': c.get('mode', 'remplacer'), 'relief': int(c.get('relief', 100)), 'couleur': int(c.get('couleur', 100)), 'raccord_mm': f, 'decalage_mm': 0}
    T, st = F.prepare(B, V, S['bord'], S['poids'], S['K'], S['vue'], bord)
    if st['ecart_couleur'] > S.get('ecart', 60): raise ValueError('les deux têtes ne se superposent pas sur cette photo')
    V = {**V, 'P': V['P'] * st['echelle'], 's': V['s'] * st['echelle']}; tete = lambda N: (N['P'] - S['o']) @ S['R']
    if entier(Z) and o['mode'] == 'remplacer':                            # toute la tete : pas de couture sur le visage, une seule coupe au cou
        bas = S['rep']['cou'] - (.06 if set(COU) <= set(Z) else 0); w = lambda N: lisse((tete(N)[:, 1] - bas) / (f / 1000) + .5); return coupe(B, V, w(B), w(V)), st
    N = F.applique(T, o) if bord is not None else B
    if o['mode'] == 'remplacer' and any(z[1] == 'b' and z[0] in 'hb' for z in Z): N = coupe(N, V, *(poids_arriere(tete(x), Z, S['rep'], f / 1000) for x in (N, V)))
    return N, st


def photo(R):
    """ce que la photo dit de la tete : masques, zones, camera"""
    from flame_outils import F as FACES; from studio_serveur import repere; import cv2
    raw = next(Path(R).glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; s = np.load(raw / pr / 'sapiens_raw_0.npz'); c = np.load(raw / pr / 'cam_tete.npz'); K = c['K'].astype(np.float64).copy(); K[:2, 2] -= s['crop_xy']
    seg, al = s['seg'], s['alpha'].astype(np.float32); u = max(1, round(max(seg.shape) / 1600)); h, l = seg.shape[0] // u, seg.shape[1] // u; seg, al = cv2.resize(seg, (l, h), interpolation=cv2.INTER_NEAREST), cv2.resize(al, (l, h), interpolation=cv2.INTER_AREA); K[:2] /= u
    px = .001 * K[0, 0] / float(np.median(c['Xc'][:, 2])); X0 = np.load(raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X0); V = (X0 - o0) @ R0; w = sommets(V); im = F.poids_image((c['uv'].astype(np.float64) - s['crop_xy']) / u, FACES, w, h, l); o, Q = repere(c['Xc'].astype(np.float64))
    return {'lab': etiquettes(seg, al, im), 'bord': F.zone(seg, al, 12 * px, True), 'poids': None, 'K': K, 'vue': F.rendu(K, l, h), 'px_mm': px, 'o': o, 'R': Q, 'rep': reperes(V)}


def verifie(L):
    """zones et reglages ramenes a ce qui existe ; un calque vide est une erreur"""
    if not isinstance(L, list) or not 1 <= len(L) <= 8: raise ValueError('de un à huit calques')
    for c in L:
        c['zones'] = [z for z in dict.fromkeys(c.get('zones') or []) if z in TOUT]
        if not c['zones']: raise ValueError('un calque n’a aucune zone')
        c['mode'] = 'adapter' if c.get('mode') == 'adapter' else 'remplacer'; c['raccord_mm'] = min(40, max(1, float(c.get('raccord_mm', 8))))
        for k in ('relief', 'couleur'): c[k] = min(100, max(0, int(c.get(k, 100))))
    return L


def pile(R, base, sortie, L):
    from calage_rayons import ecrire_ply
    N, S, I = F.lit(base), photo(R), []
    for i, c in enumerate(verifie(L)):
        N, st = pose_calque(N, F.lit(c['fichier']), c, S); I.append(st); print(f'calque {i + 1} sur {len(L)}', flush=True)
    ecrire_ply(sortie, N['P'], N['c'], N['o'], N['s'], N['q']); return {'calques': I, 'points': len(N['P'])}


if __name__ == '__main__':
    A = sys.argv[1:]
    if len(A) != 4: sys.exit(__doc__)
    try: print('OK pile', json.dumps(pile(Path(A[0]), A[1], A[2], json.loads(Path(A[3]).read_text(encoding='utf-8')))))
    except ValueError as e: sys.exit(f'Pile : {e}')

"""Corrections de forme separees par zone, pour les curseurs de l'atelier.
Chaque etape de forme (paupieres, nez, dos du nez, contour, menton, levres) garde la tete d'avant en *_avant_<etape>.npz : la difference entre deux copies est son deplacement.
Curseur a s % : tete + (s/100 - 1) x deplacement de la zone. A 100 % rien ne change, a 0 % la correction de la zone est retiree. La somme des zones est exactement la somme des etapes.
Le poids garde est s/100 - 1, de MINI a MAXI ; les yeux s'arretent a -0,5 : le globe garde sa place corrigee, plus bas la paupiere s'en decolle."""
import json, numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
MINI, MAXI, SEUIL_MM = -1., .5, .3
NOMS = {'front': 'zone front', 'yeux': 'zone yeux', 'nez': 'zone nez', 'levres': 'zone levres', 'pommettes': 'zone pommettes', 'joues': 'zone joues', 'machoire': 'zone machoire', 'menton': 'zone menton'}


def etapes(P):
    """copies d'avant chaque etape, dans l'ordre ou elles ont ete faites. menton et levres ont pu se suivre dans les deux sens : la marque 'menton' dans la copie d'avant les levres le dit"""
    f = lambda e: P / f'cam_tete_repos_avant_{e}.npz'; fin = ['menton', 'levres'] if f('levres').exists() and 'menton' in np.load(f('levres')).files else ['levres', 'menton']
    return [(e, f(e)) for e in ['paupieres', 'nez', 'dos', 'contour', *fin] if f(e).exists()]


def champs(P, V, R0):
    """P : dossier de la vue principale ; V : tete au repos dans son repere R0. Retour {nom de la zone: (5023, 3) en m}"""
    from flame_outils import idx
    L = etapes(P)
    if not L: return {}
    X = [np.load(p)['Xc'].astype(np.float64) for _, p in L] + [np.load(P / 'cam_tete_repos.npz')['Xc'].astype(np.float64)]; D = {e: (X[i + 1] - X[i]) @ R0 for i, (e, _) in enumerate(L)}
    z = lambda *k: sum((D[e] for e in k if e in D), np.zeros_like(V)); yeux = np.r_[idx('left_eyeball'), idx('right_eyeball')]; h = np.clip((V[:, 1] - V[yeux, 1].mean() - .005) / .02, 0, 1); h = (h * h * (3 - 2 * h))[:, None]
    col = np.clip(cKDTree(V[idx('boundary')]).query(V)[0] / .025, 0, 1)[:, None]      # le col ne bouge pas : il porte le raccord au corps
    Z = {'front': z('contour') * h, 'yeux': z('paupieres'), 'nez': z('nez', 'dos'), 'levres': z('levres')}; S = {}
    from formes import poids_zones, BAS; from formes import fondu; w = poids_zones(V, fondu(Path(P).parents[2])); w = np.stack([w[k] for k in BAS]) + 1e-6; w /= w.sum(0); d = z('contour') * (1 - h) + z('menton'); Z.update({k: d * w[i][:, None] for i, k in enumerate(BAS)})      # bas du visage partage en quatre ; la somme reste celle des etapes
    for k, d in Z.items():
        d = d * col; d[yeux] = 0                                          # les globes, l'iris et la cornee restent en place
        if np.linalg.norm(d, axis=1).max() * 1000 >= SEUIL_MM: S[NOMS[k]] = d
    return S


def borne(nom, v): return float(min(MAXI, max(-.5 if nom == NOMS['yeux'] else MINI, v))) if nom.startswith('zone ') else float(min(1., max(0., v)))


def decalage(R, poids):
    """deplacement du aux curseurs de forme (zones, Sapiens2), repere de la tete, ou None. Les expressions ne comptent pas"""
    f = Path(R) / 'studio' / 'expressions.npz'; j = Path(R) / 'studio' / 'expressions.json'
    if not poids or not f.exists() or not j.exists(): return None
    forme = {m['nom'] for m in json.loads(j.read_text(encoding='utf-8'))['morphs'] if m['groupe'] == 'forme'}; z = np.load(f); n = list(z['noms']); L = [(k, borne(k, float(v))) for k, v in poids.items() if k in forme and k in n]
    return sum((v * z['D'][n.index(k)].astype(np.float64) for k, v in L), np.zeros((5023, 3))) if any(v for _, v in L) else None


def applique(X, D):
    """X : sommets dans le repere d'une camera"""
    if D is None: return X
    from studio_serveur import repere
    return X + D @ repere(X)[1].T

"""Nuages de splats des moteurs externes non poses sur la tete (LHM++, LAM, Disco4D...) : les montrer dans l'atelier.
Mis a une taille plausible et au bon endroit d'apres leur encombrement seulement : ce n'est PAS un calage. Le fichier du moteur n'est jamais modifie."""
import json, math, os
from pathlib import Path
import numpy as np

# moteurs dont la sortie contient des gaussiennes : ce qu'elles montrent, et si le moteur donne aussi un maillage (il reste alors des deux cotes)
SORTIES = {'sharp_natif': ('scene', False), 'uika': ('tete', False), 'facelift': ('tete', False), 'orbite360': ('tete', False), 'cap4d': ('tete', False), 'lam': ('tete', False), 'iga': ('tete', False), 'gagavatar': ('tete', False), 'gtavatar': ('tete', False),
           'lhmpp': ('corps', False), 'disco4d': ('corps', True), 'persona': ('corps', False), 'gsavatar': ('corps', False), 'webavatar': ('corps', False), 'multivues': ('scene', False), 'worldmirror': ('scene', False)}
CHAMPS = {'x', 'y', 'z', 'opacity', 'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3', 'f_dc_0', 'f_dc_1', 'f_dc_2'}
STATURE, TETE, SOMMET = 1.70, .30, .14                                  # m ; SOMMET : haut du crane au-dessus de l'origine des tetes de l'atelier


def en_splats(p):
    """vrai si ce .ply est un nuage de gaussiennes (et non des points ou un maillage) : lit l'en-tete seulement"""
    try:
        with open(p, 'rb') as f: t = f.read(8192).split(b'end_header')[0].decode('ascii', 'ignore')
    except OSError: return False
    return t.startswith('ply') and CHAMPS <= {l.split()[-1] for l in t.splitlines() if l.startswith('property ')}


def trouve(R, m):
    """le nuage du dernier calcul reussi : le plus gros .ply de gaussiennes de sa sortie"""
    if m not in SORTIES: return None
    L = [p for p in (Path(R) / 'splats/externe' / m / 'sortie').rglob('*.ply') if en_splats(p)]
    return max(L, key=lambda p: p.stat().st_size, default=None)


def couche(m):
    import moteurs
    return 'nuage ' + moteurs.MOTEURS[m]['nom']


def couches(R, nom):
    """couches a montrer dans le studio"""
    import mesures, moteurs
    try: st = float(mesures.lire(Path(R)).get('stature_cm') or 0) / 100
    except (OSError, ValueError, TypeError): st = None
    L = []
    for m in SORTIES:
        if m in moteurs.POSES: continue
        try: f = affichage(R, m, st)
        except Exception as e: print(f'nuage {m} illisible : {e}', flush=True); continue      # une sortie abimee n'empeche pas d'ouvrir la personne
        if f: L.append({'nom': couche(m), 'type': 'splat', 'ply': f'/api/nuage/{nom}/{m}', 'url': f'/nuages/{nom}/{m}.splat?{int(f.stat().st_mtime)}'})
    return L


def tours(R, m):
    """quarts de tour choisis dans l'atelier (x, y, z)"""
    try: q = json.loads((Path(R) / 'splats' / 'nuages_libres.json').read_text(encoding='utf-8'))[m]; return [int(a) % 4 for a in q][:3] if len(q) == 3 else [0, 0, 0]
    except (OSError, ValueError, KeyError, TypeError): return [2, 0, 0] if m in ('sharp_natif', 'worldmirror') else [0, 0, 0]


def tourne(R, m, axe):
    """un quart de tour de plus autour de l'axe de l'ecran ; l'ordre compte, d'ou la matrice recalculee en quarts de tour"""
    if m not in SORTIES or axe not in (0, 1, 2): raise ValueError('rotation inconnue')
    f = Path(R) / 'splats' / 'nuages_libres.json'
    try: j = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError): j = {}
    M = quart(axe) @ matrice(tours(R, m)); j[m] = next([a, b, c] for a in range(4) for b in range(4) for c in range(4) if np.array_equal(matrice([a, b, c]), M))
    tmp = f.with_suffix('.tmp'); tmp.write_text(json.dumps(j), encoding='utf-8'); os.replace(tmp, f); return j[m]


def quart(axe, n=1):
    c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][n % 4]; M = np.eye(3, dtype=int); a, b = [(1, 2), (2, 0), (0, 1)][axe]; M[a, a] = M[b, b] = c; M[a, b] = -s; M[b, a] = s; return M


def matrice(q): return quart(2, q[2]) @ quart(1, q[1]) @ quart(0, q[0])


def place(X, a, genre, stature=STATURE):
    """echelle et deplacement : hauteur d'un corps ou d'une tete, sommet du crane a sa place. X deja tourne, a : opacite"""
    k = a > .3 if (a > .3).sum() > 100 else np.ones(len(X), bool); b, h = np.percentile(X[k], [.5, 99.5], axis=0); m = (b + h) / 2; H = max(h[1] - b[1], 1e-6)
    if genre == 'corps': s = stature / H; return s, np.array([-s * m[0], SOMMET - s * h[1], -s * m[2]])
    s = TETE / H if genre == 'tete' else .6 / max((h - b).max(), 1e-6); return s, -s * m


def affichage(R, m, stature=None):
    """fichier .splat pour l'ecran, refait seulement si le nuage, ses quarts de tour ou la stature ont change ; None sans nuage"""
    p = trouve(R, m)
    if not p: return None
    q = tours(R, m); f = Path(R) / 'splats/externe' / m / 'affichage.splat'; c = f.with_suffix('.json'); st = stature if stature and 1. <= stature <= 2.3 else STATURE
    cle = {'source': p.name, 'date': p.stat().st_mtime, 'octets': p.stat().st_size, 'tours': q, 'stature': st}
    try:
        if f.is_file() and json.loads(c.read_text(encoding='utf-8')) == cle: return f
    except (OSError, ValueError): pass
    from plyfile import PlyData
    from scipy.spatial.transform import Rotation
    from facelift_tete import ecrit_splat
    v = PlyData.read(str(p))['vertex'].data.copy(); X = np.c_[v['x'], v['y'], v['z']].astype(float); a = 1 / (1 + np.exp(-v['opacity'].astype(float)))
    bon = np.isfinite(X).all(1) & np.isfinite(a) & (a > .004); v, X, a = v[bon], X[bon], a[bon]
    if not len(v): return None
    M = matrice(q); X = X @ M.T; s, t = place(X, a, SORTIES[m][0], st); r_ = [f'rot_{i}' for i in (1, 2, 3, 0)]; Q = np.stack([v[n] for n in r_], 1).astype(float); Q[np.linalg.norm(Q, axis=1) < 1e-9] = (0, 0, 0, 1)
    for n, x in zip(('x', 'y', 'z', *r_), (*(s * X + t).T, *(Rotation.from_matrix(M) * Rotation.from_quat(Q)).as_quat().T)): v[n] = x
    for i in range(3): v[f'scale_{i}'] += math.log(s)
    tmp = f.with_suffix('.tmp'); ecrit_splat(v, tmp); os.replace(tmp, f); c.write_text(json.dumps(cle), encoding='utf-8'); return f

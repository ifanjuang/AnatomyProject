"""Mesures prises sur la personne (stature, masse, tours au metre ruban) : la verite de reference des moteurs de corps.
Elles restent dans le dossier de la personne (<tete>/mesures.json), hors du depot."""
import json, math, struct, numpy as np
from pathlib import Path

CHAMPS = {'stature_cm': (50, 250), 'masse_kg': (10, 300), 'tour_poitrine_cm': (30, 200), 'tour_taille_cm': (30, 200), 'tour_hanches_cm': (30, 200), 'longueur_bras_cm': (20, 120), 'entrejambe_cm': (20, 130)}


def lire(R):
    try: return json.loads((Path(R) / 'mesures.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def ecrit(R, j):
    """valeur vide : mesure retiree ; hors bornes : refusee"""
    d = {}
    for k, (a, b) in CHAMPS.items():
        x = str(j.get(k) if j.get(k) is not None else '').strip().replace(',', '.')
        if not x: continue
        x = float(x)
        if not (math.isfinite(x) and a <= x <= b): raise ValueError(f'{k} : entre {a} et {b}')
        d[k] = x
    if j.get('sexe') in ('female', 'male'): d['sexe'] = j['sexe']
    if j.get('caler_export'): d['caler_export'] = True
    (Path(R) / 'mesures.json').write_text(json.dumps(d, indent=1), encoding='utf-8'); return d


def positions_glb(p):
    b = Path(p).read_bytes(); n = struct.unpack('<I', b[12:16])[0]; g = json.loads(b[20:20 + n]); bn = b[28 + n:]
    a = g['accessors'][g['meshes'][0]['primitives'][0]['attributes']['POSITION']]; v = g['bufferViews'][a['bufferView']]
    return np.frombuffer(bn, np.float32, a['count'] * 3, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, 3).astype(np.float64)


def hauteur_modele(R):
    """hauteur (m) du corps au repos, debout, du sommet du crane aux pieds ; None sans corps"""
    C = Path(R) / 'corps'
    try:
        droit = np.array(json.loads((C / 'corps.json').read_text(encoding='utf-8'))['rotation'], float)
        P = np.concatenate([positions_glb(C / 'corps.glb'), np.load(C / 'tete_col.npz')['V'].astype(np.float64)])
    except (OSError, KeyError, ValueError, struct.error): return None
    return float(np.ptp((P @ droit.T)[:, 1]))


def facteur_stature(R):
    """facteur d'echelle a appliquer a l'export quand la personne le demande, sinon 1"""
    d = lire(R); h = hauteur_modele(R) if d.get('caler_export') and d.get('stature_cm') else None
    return d['stature_cm'] / 100 / h if h else 1.0


def etat(R):
    h = hauteur_modele(R); return lire(R) | ({'hauteur_modele_cm': round(100 * h, 1)} if h else {})

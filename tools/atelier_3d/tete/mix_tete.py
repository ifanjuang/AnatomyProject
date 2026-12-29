"""Deux resultats de la meme photo reunis, sans toucher aux deux d'origine. worker, -I.
usage : mix_tete.py <dossier tete A> <dossier tete B> <reglages.json>      ecrit <A>/mix/<id>/resultat.splat ou tete.glb
genre pile : A est la base, chaque calque a sa tete et ses zones (splats_pile.py) ; splats : A tete complete, B visage (splats_fusion.py) ; corps : splats de A poses sur le corps de B (splats_corps.py) ; mesh : forme et couleur de B dosees sur A (memes sommets, memes UV)."""
import json, shutil, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
import fix_tete as X


def moteur(R): return X.reglages(R).get('splats_moteur')
def json_de(texte, cle): return json.loads(texte[texte.rindex(cle) + len(cle):].splitlines()[0])


def splats(A, B, O, o):
    """les deux nuages dans la camera de la photo ; meme photo et meme focale, donc meme camera"""
    a, b = moteur(A), moteur(B); H, G = X.appui(A), X.appui(B); t = O / 'calcul.ply'
    r = {'mode': 'adapter' if o.get('mode') == 'adapt' else 'remplacer', 'zone': 'visage et cheveux' if o.get('zone') == 'hair' else 'visage', 'relief': int(o.get('shape', 100)), 'couleur': int(o.get('colour', 100)), 'raccord_mm': int(o.get('blend', 20))}
    try: info = json_de(X.lance(T / 'splats_fusion.py', H, X.pose_juste(A, H, a, O / 'juste_a.ply'), X.pose_juste(B, G, b, O / 'juste_b.ply'), t, json.dumps(r)), 'OK fusion '); X.superpose(info); info['points'] = X.ecrit(t, O, *X.vers_ecran(A, H, a, info['echelle'] if a == 'sharp_natif' else 1.)); return info
    finally: [f.unlink(missing_ok=True) for f in (t, *O.glob('juste_*.ply'))]


def pile(A, B, O, o):
    """A est la base ; chaque calque vient d'une autre tete, faite sur la meme photo"""
    a = moteur(A); H = X.appui(A); t, j = O / 'calcul.ply', O / 'pile.json'; L = []
    for c in o['calques']:
        R = A.parent / c['tete']; m = moteur(R); print(f'calque {c["tete"]}', flush=True)
        L.append({'fichier': str(X.dans_camera(R, R if m == 'sharp_natif' else X.appui(R), m)), 'zones': c['zones'], 'mode': 'adapter' if c.get('mode') == 'adapt' else 'remplacer', 'relief': int(c.get('shape', 100)), 'couleur': int(c.get('colour', 100)), 'raccord_mm': int(c.get('blend', 8))})
    j.write_text(json.dumps(L), encoding='utf-8')
    try: info = json_de(X.lance(T / 'splats_pile.py', H, X.pose_juste(A, H, a, O / 'juste_a.ply'), t, j), 'OK pile '); info['points'] = X.ecrit(t, O, *X.vers_ecran(A, H, a)); return info
    finally: [f.unlink(missing_ok=True) for f in (t, *O.glob('juste_*.ply'))]


def corps(A, B, O, o):
    """B porte le corps ; les splats de A sont lus dans la meme camera"""
    if not (B / 'corps/corps.npz').is_file(): sys.exit('B n’a pas de corps.')
    t = O / 'calcul.ply'
    try: info = json_de(X.lance(T / 'splats_corps.py', B, X.dans_camera(A, X.appui(A), moteur(A)), t, json.dumps({'points': 700000, 'habits': False, 'lumiere': True, 'couleur': True})), 'OK tete et corps '); info['points'] = X.ecrit(t, O, *X.vers_ecran(B, B, 'sapiens')); return info
    finally: t.unlink(missing_ok=True)


def repos(R):
    """sommets FLAME au repos, dans le repere affiche"""
    from studio_serveur import repere
    raw = X.brut(R); V = np.load(raw / X.principale(raw) / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o, Q = repere(V); return (V - o) @ Q


def mesh(A, B, O, o):
    from flame_outils import F
    from formes import poids_zones
    from PIL import Image
    from remplir_texture import change_couleur
    import cv2
    a, b = (R / 'studio' / f'{R.name}.glb' for R in (A, B)); f, c = float(o.get('shape', 100)) / 100, float(o.get('colour', 0)) / 100
    if not f and not c: sys.exit('Forme et couleur à zéro : rien à mélanger.')
    V, W = repos(A), repos(B); w = np.clip(sum(x for k, x in poids_zones(V).items() if k != 'crane'), 0, 1) if o.get('zone') != 'head' else np.ones(len(V)); D = (W - V) * (f * w)[:, None]; g = X.deplace(a.read_bytes(), V, D, F.astype(int)) if f else a.read_bytes(); im = {}
    change_couleur(b.read_bytes(), lambda x: (im.update(b=np.asarray(x, np.float32)), x)[1])
    def peint(x):
        y = x
        if c:
            z = im['b'] if im['b'].shape == x.shape else cv2.resize(im['b'], (x.shape[1], x.shape[0]), interpolation=cv2.INTER_AREA); plein = (z.sum(2, keepdims=True) >= 12) & (np.asarray(x).sum(2, keepdims=True) >= 12); y = np.where(plein, x * (1 - c) + z * c, x)
        Image.fromarray(np.asarray(y).round().clip(0, 255).astype(np.uint8)).save(O / 'albedo.png'); return y
    X.pose(O / 'tete.glb', change_couleur(g, peint)); return {'max_mm': float(np.linalg.norm(D, axis=1).max() * 1000), 'couleur': c}


if __name__ == '__main__':
    if len(sys.argv) != 4: sys.exit(__doc__)
    A, B = (Path(x).resolve() for x in sys.argv[1:3]); o = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8')); O = A / 'mix' / o['id']; O.mkdir(parents=True, exist_ok=True)
    try: info = {'pile': pile, 'splats': splats, 'corps': corps, 'mesh': mesh}[o['genre']](A, B, O, o)
    except ValueError as e: sys.exit(str(e))
    (O / 'mix.json').write_text(json.dumps({**o, 'metric_validated': False, **info}, ensure_ascii=False, default=float), encoding='utf-8'); print('OK mix', json.dumps(info, ensure_ascii=False, default=float)[:300])

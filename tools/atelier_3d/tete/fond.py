"""Fond retire avant ou apres un calcul. worker, -I.
usage : fond.py avant <travail.json>            {"photos": [...], "dossier": "...", "commande": [...]} : copies sur fond blanc (memes noms), puis la commande avec ces copies
        fond.py apres <dossier tete> <sortie.ply>   splats SHARP natifs : seuls restent ceux qui tombent sur la personne dans la photo
La personne est le plus grand sujet trouve par Sapiens2, cheveux compris. Les photos d'origine ne changent pas."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))


def remplace(commande, D): return [D.get(Path(x).as_posix(), x) if isinstance(x, str) else x for x in commande]


def avant(f):
    from photos_outils import variantes
    j = json.loads(Path(f).read_text(encoding='utf-8')); V = Path(j['dossier']) / 'versions'      # nom attendu par SHARP, qui y cherche le decor flou
    L = [{'origine': p, 'sans_fond': True, 'agrandie': '', 'fichier': (V / Path(p).name).as_posix()} for p in dict.fromkeys(Path(p).as_posix() for p in j['photos'])]
    variantes({'photos': L}); D = {x['origine']: x['fichier'] for x in L}; c = Path(j['config'])      # la photo de SHARP est aussi nommee dans les reglages
    t = c.read_text(encoding='utf-8')
    for a, b in D.items(): t = t.replace(json.dumps(a, ensure_ascii=False), json.dumps(b, ensure_ascii=False))
    c.write_text(t, encoding='utf-8')
    import gc, torch
    gc.collect(); torch.cuda.empty_cache(); return subprocess.run(remplace(j['commande'], D)).returncode


def dedans(P, f, taille, m, marge):
    """vrai pour chaque point qui tombe sur la personne ; P : camera de la photo (y vers le bas), m : masque, marge en px du masque"""
    import cv2
    l, h = taille; H, L = m.shape; k = cv2.dilate((m > .5).astype(np.uint8), np.ones((2 * marge + 1,) * 2, np.uint8)); z = np.maximum(P[:, 2], 1e-6)
    u = ((P[:, 0] / z * f + l / 2) * L / l).astype(int); v = ((P[:, 1] / z * f + h / 2) * H / h).astype(int); d = (P[:, 2] > 0) & (u >= 0) & (u < L) & (v >= 0) & (v < H); d[d] = k[v[d], u[d]] > 0; return d


def apres(R, sortie):
    from PIL import Image
    from plyfile import PlyData, PlyElement
    from analyse import Analyse, reduit
    from orbite360 import personne
    from photos_outils import droite
    import nuage_libre
    f = nuage_libre.trouve(R, 'sharp_natif')
    if not f: raise ValueError('splats SHARP introuvables')
    c = json.loads((f.parent / 'camera.json').read_text(encoding='utf-8')); im = reduit(droite(c['photo']), 2048); m = personne(np.asarray(Analyse({}, None).alphas('fond', [im])[0], np.float32))
    v = PlyData.read(str(f), mmap=False)['vertex'].data; g = dedans(np.c_[v['x'], v['y'], v['z']].astype(float), c['f_px'], c['taille'], m, max(2, max(m.shape) // 500))
    if g.sum() < 1000: raise ValueError('presque rien ne resterait : personne mal reperee sur cette photo')
    if g.all(): raise ValueError('Rien à retirer : aucun point sur le fond.')
    PlyData([PlyElement.describe(v[g].copy(), 'vertex')]).write(str(sortie)); print('OK fond', json.dumps({'gardes': int(g.sum()), 'retires': int((~g).sum())}))


if __name__ == '__main__':
    try:
        if sys.argv[1:2] == ['avant']: sys.exit(avant(sys.argv[2]))
        elif sys.argv[1:2] == ['apres']: apres(Path(sys.argv[2]), sys.argv[3])
        else: sys.exit(__doc__)
    except ValueError as e: sys.exit(f'Fond : {e}')

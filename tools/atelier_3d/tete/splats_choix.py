"""Splats d'une tete deja faite, methode et corrections au choix dans l'atelier. worker, -I.
usage : splats_choix.py <dossier tete> <methode> [options json]   ecrit splats/<fichier>.ply et garde les options dans splats/choix.json
Rien d'autre n'est recalcule : la forme, les textures et les autres methodes ne bougent pas."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, subprocess, os, time
from pathlib import Path
T = Path(__file__).parent; W = sys.executable
# methode : (nom, fichiers, couche du studio, texte, {correction: (nom, valeur de depart)})
METHODES = {
    'avatar': ('FlexAvatar', ['avatar_photo'], 'avatar photo', 'La plus ressemblante, cheveux compris. 2 à 4 minutes.', {'detail': ('Détail des photos sur le visage', True), 'agrandir': ('Agrandir les petites photos (détail deviné)', True)}),
    'sapiens': ('Sapiens2 5B', ['tete_sapiens', 'comble_flame'], 'splats Sapiens2', 'Très fidèle sous l’angle de la photo principale. Vide derrière.', {'caler': ('Relief calé sur notre forme', True), 'combler': ('Combler le non-vu avec la texture', True)}),
    'sharp': ('SHARP', ['tete_sharp'], 'splats SHARP', 'Une seule photo, très net de face, déformé de côté.', {'caler': ('Relief calé sur notre forme', True)}),
    'hybride': ('Hybride', ['tete_hybride'], 'splats hybrides', 'Peau sur notre maillage, cheveux Sapiens2 et SHARP. Calcule aussi ces deux-là.', {'maillage': ('Peau posée sur le maillage', True), 'cheveux_sharp': ('Cheveux SHARP au lieu de Sapiens2', False), 'couleur': ('Couleur réglée sur toutes les photos', True)}),
    'match': ('MATCH', ['tete_match'], 'splats MATCH', 'Tête complète, mais plus floue et parfois tachée.', {'miroir': ('Photos aussi en miroir', True)}),
}


def options(m, o): return {k: bool((o or {}).get(k, d)) for k, (_, d) in METHODES[m][4].items()}


def etat(R):
    j = R / 'splats/choix.json'; g = json.loads(j.read_text(encoding='utf-8')) if j.exists() else {}
    return [{'cle': m, 'nom': n, 'couche': c, 'texte': t, 'fait': (R / 'splats' / f'{f[0]}.ply').exists(), 'fixes': [{'cle': k, 'nom': a, 'actif': g.get(m, {}).get(k, d)} for k, (a, d) in x.items()]} for m, (n, f, c, t, x) in METHODES.items()]


def effacer(R):
    """splats faits a la demande : ils n'iraient plus avec une tete refaite"""
    SP = R / 'splats'; j = SP / 'choix.json'
    if not j.exists(): return
    for m in json.loads(j.read_text(encoding='utf-8')):
        for f in METHODES.get(m, (0, []))[1]:
            (SP / f'{f}.ply').unlink(missing_ok=True); (R / 'studio' / f'{f}.splat').unlink(missing_ok=True)
    (SP / 'travail.json').unlink(missing_ok=True); j.unlink()


def lance(*c, py=W):
    r = subprocess.run([str(x) for x in (py, '-I', '-W', 'ignore', '-X', 'utf8', *c)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    if r.returncode: sys.exit(f'{Path(str(c[0])).stem} : ' + ' | '.join((r.stdout + r.stderr).strip().splitlines()[-3:])[-400:])
    return r.stdout


if __name__ == '__main__':
    R = Path(sys.argv[1]).resolve(); m = sys.argv[2]; t0 = time.time()
    if m not in METHODES: sys.exit('methode inconnue')
    o = options(m, json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}); SP = R / 'splats'; SP.mkdir(exist_ok=True); raw = next(R.glob('travail/9F-bake-uv-*')); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); cam = raw / pr / 'cam_tete.npz'
    import numpy as np; sys.path.insert(0, str(T)); from studio_serveur import chemin_photo
    ph = {v: chemin_photo(rg, v, R.name) for v in fo['vues']}
    if not ph[pr]: sys.exit('photo principale introuvable')

    def sharp(c):
        J = dict(photo=ph[pr].as_posix(), cam=cam.as_posix(), focale=float(np.load(cam)['K'][0, 0]), sortie=SP.as_posix(), conformer=.7 if c else 0., scene=False, marge=.25); (SP / 'travail.json').write_text(json.dumps(J)); lance('-u', T / 'sharp_tete.py', SP / 'travail.json')

    def sapiens(c, comble):
        J = dict(sapiens=(raw / pr / 'sapiens_raw_0.npz').as_posix(), cam=cam.as_posix(), sortie=SP.as_posix(), conformer=.7 if c else 0., combler=comble, orientes=True, pas=2, albedo=(R / 'textures/albedo.png').as_posix(), flame_uv=(RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'))
        (SP / 'travail_sapiens.json').write_text(json.dumps(J), encoding='utf-8')
        if not comble: (SP / 'comble_flame.ply').unlink(missing_ok=True)
        lance(T / 'sapiens_splats.py', SP / 'travail_sapiens.json')

    faits = {m: o}
    if m == 'avatar':
        if o['detail']: lance(T / 'avatar_photo.py', R, '2048', *([] if o['agrandir'] else ['sans-agrandir']))
        else: lance(T / 'avatar_flex.py', R, 300); lance(T / 'avatar_brut.py', R)
    elif m == 'sharp': sharp(o['caler'])
    elif m == 'sapiens': sapiens(o['caler'], o['combler'])
    elif m == 'match': lance(T / 'splats_match.py', R, *(['miroir'] if o['miroir'] else []))
    else:
        sharp(True); sapiens(True, True); peau = 'maillage' if o['maillage'] else 'sapiens'; faits |= {'sharp': {'caler': True}, 'sapiens': {'caler': True, 'combler': True}}
        if o['maillage']: lance(T / 'surfels_maillage.py', SP, json.dumps({'points': 800000, 'dense': 10, 'yeux_maillage': False, 'coque_mm': 8.}))
        lance(T / 'splats_hybride.py', SP, 'sharp' if o['cheveux_sharp'] else 'sapiens', peau)
        if o['couleur'] and len(fo['vues']) > 1:
            b = SP / 'tete_hybride_brut.ply'; b.unlink(missing_ok=True); (SP / 'tete_hybride.ply').rename(b)
            try: lance(T / 'optim_splats.py', R, b, SP / 'tete_hybride.ply', json.dumps({'iters': 300, 'deplacement': False, 'tailles': False, 'lr_couleur': .01, 'poids_maitre': 5, 'photos': {v: p.as_posix() for v, p in ph.items() if p}}))
            finally:
                if (SP / 'tete_hybride.ply').exists(): b.unlink()
                else: b.rename(SP / 'tete_hybride.ply')
        (SP / 'tete_maillage.ply').unlink(missing_ok=True)
    j = SP / 'choix.json'; g = json.loads(j.read_text(encoding='utf-8')) if j.exists() else {}; j.write_text(json.dumps({**g, **faits}, indent=1), encoding='utf-8'); print(f'OK splats {METHODES[m][0]} en {time.time() - t0:.0f} s')

"""Tete en splats seule : ni maillage, ni GNM, ni Sapiens2. worker, -I.
usage : splats_seuls.py <nom> <photo...> --config <reglages.json> [--principale <fichier>]
La photo principale (sinon la premiere) va au moteur choisi (splats_moteur) ; le nuage est pose droit, a l'echelle d'un ecart moyen
entre les yeux. Le maillage peut etre ajoute plus tard : la tete est alors refaite par tete.py avec les memes photos."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; _sys.path.pop()
import argparse, hashlib, json, sys, time
from pathlib import Path
sys.path.append(str(Path(__file__).parent)); import moteurs

SEULS = ('facelift',)                                                  # moteurs qui n'ont besoin que d'une photo ; les autres partent des cameras de la tete


def est_seul(R):
    """tete sans maillage et reussie : un calcul arrete en route ne laisse pas de tete vide dans la liste"""
    return any((Path(R) / 'splats' / f'{f}.ply').is_file() for f, _ in moteurs.POSES.values()) and moteurs.sans_maillage(R)


def scene(R, nom):
    """ce que le studio charge pour une tete sans maillage"""
    couches = []
    for m, (f, c) in moteurs.POSES.items():                            # .splat pour l'ecran (le studio affiche mal ce .ply), .ply a telecharger
        p, e = R / 'splats' / f'{f}.ply', R / 'splats/externe' / m / 'sortie' / f'{f}.splat'
        if p.is_file(): couches.append({'nom': c, 'type': 'splat', 'ply': f'/tetes/{nom}/splats/{f}.ply', 'url': f'/tetes/{nom}/splats/{e.relative_to(R / "splats").as_posix() if e.is_file() else p.name}?{int(p.stat().st_mtime)}'})
    return {'nom': nom, 'seul': True, 'couches': couches, 'vues': [], 'maps': {}, 'liste_maps': [], 'sapiens': [], 'expressions': None, 'poils': None, 'corps': None, 'lumieres': None, 'regards': {},
            'transformation': {'echelle': [1, 1, 1], 'rotation_deg': [0, 0, 0], 'translation_m': [0, 0, 0], 'unite': 'm', 'formats': ['splats_ply']}, 'note': ''}


def principal():
    ap = argparse.ArgumentParser(); ap.add_argument('nom'); ap.add_argument('photos', nargs='+', type=Path); ap.add_argument('--config', type=Path, required=True); ap.add_argument('--principale'); a = ap.parse_args()
    C = json.loads(a.config.read_text(encoding='utf-8')); m = C.get('splats_moteur'); t0 = time.time(); R = Path(_ch.SORTIE) / a.nom
    if m not in SEULS: sys.exit('sans maillage, choisir FaceLift')
    if (R / 'textures' / 'albedo.png').exists(): sys.exit('cette personne a deja un maillage : changer seulement ses splats')
    L = sorted((p.resolve() for p in a.photos), key=lambda p: p.name != a.principale)                      # tri stable : la principale d'abord
    vues = {'p' + hashlib.sha1(f'{p}|{p.stat().st_size}|{p.stat().st_mtime_ns}'.encode()).hexdigest()[:8]: p.as_posix() for p in L}      # meme empreinte que tete.py
    R.mkdir(parents=True, exist_ok=True); f = R / 'reglages.json'; avant = f.read_bytes() if f.exists() else None
    f.write_text(json.dumps({**C, 'forme': 'aucune', 'photos': [p.name for p in L], 'vues': vues, 'principale': next(iter(vues))}, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'[{0:4d} s] tete en splats ({m}), sans maillage, photo {L[0].name}', flush=True)
    try: moteurs.lance(R, m, moteurs.valeurs(m, {}))
    except BaseException:                                              # echec ou arret : pas de tete vide dans la liste
        f.write_bytes(avant) if avant else f.unlink(missing_ok=True); raise
    print(f'[{int(time.time() - t0):4d} s] fini : {R}', flush=True)


if __name__ == '__main__':
    try: principal()
    except ValueError as e: sys.exit(str(e))

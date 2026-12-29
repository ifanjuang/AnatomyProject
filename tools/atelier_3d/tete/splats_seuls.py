"""Tete en splats seule : ni maillage, ni GNM, ni Sapiens2. worker, -I.
usage : splats_seuls.py <nom> <photo...> --config <reglages.json> [--principale <fichier>]
La photo principale (sinon la premiere) va au moteur choisi (splats_moteur) ; le nuage est pose droit, a l'echelle d'un ecart moyen
entre les yeux. Le maillage peut etre ajoute plus tard : la tete est alors refaite par tete.py avec les memes photos."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; _sys.path.pop()
import argparse, hashlib, json, subprocess, sys, time
from pathlib import Path
sys.path.append(str(Path(__file__).parent)); import moteurs

SEULS = tuple(m for m, M in moteurs.MOTEURS.items() if M['externe'])                                                  # moteurs qui n'ont besoin que d'une photo ; pour les autres, tete.py s'arrete apres la camera et la forme


def est_seul(R):
    """tete sans maillage et reussie : un calcul arrete en route ne laisse pas de tete vide dans la liste"""
    import splats_choix, nuage_libre, formes_libres
    return moteurs.sans_maillage(R) and (any(formes_libres.trouve(R, m) for m in formes_libres.SORTIES) or any(nuage_libre.trouve(R, m) for m in nuage_libre.SORTIES if m not in moteurs.POSES) or any((Path(R) / 'splats' / f'{f}.ply').is_file() for f in [*(f for f, _ in moteurs.POSES.values()), *(M[1][0] for M in splats_choix.METHODES.values())]))


def nuages_ecran(R, nom):
    """nuages des moteurs cales sur la camera : ramenes dans le repere de la tete, refaits seulement s'ils ont change"""
    import splats_choix, subprocess
    R = Path(R); st = R / 'studio'; F = dict.fromkeys(f for M in splats_choix.METHODES.values() for f in M[1]); C = {f: M[2] for M in splats_choix.METHODES.values() for f in M[1][:1]}; L = [f for f in F if (R / 'splats' / f'{f}.ply').is_file()]
    vieux = [f for f in L if not (st / f'{f}.splat').is_file() or (st / f'{f}.splat').stat().st_mtime < (R / 'splats' / f'{f}.ply').stat().st_mtime]
    if vieux:
        raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']
        r = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(Path(__file__).parent / 'export_tete.py'), str(R), nom, str(raw / pr / 'cam_tete_repos.npz'), json.dumps({'formats': ['splat'], 'dossier': 'studio', 'splats': vieux})], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode: raise RuntimeError((r.stdout + r.stderr)[-500:])
    return [{'nom': C.get(f, 'complement FLAME'), 'type': 'splat', 'ply': f'/tetes/{nom}/splats/{f}.ply', 'url': f'/tetes/{nom}/studio/{f}.splat?{int((st / f"{f}.splat").stat().st_mtime)}'} for f in L]


def scene(R, nom):
    """ce que le studio charge pour une tete sans maillage"""
    import nuage_libre, formes_libres
    couches = [*nuages_ecran(R, nom), *nuage_libre.couches(R, nom), *formes_libres.couches(R, nom)]
    for m, (f, c) in moteurs.POSES.items():                            # .splat pour l'ecran (le studio affiche mal ce .ply), .ply a telecharger
        p, e = R / 'splats' / f'{f}.ply', R / 'splats/externe' / m / 'sortie' / f'{f}.splat'
        if p.is_file(): couches.append({'nom': c, 'type': 'splat', 'ply': f'/tetes/{nom}/splats/{f}.ply', 'url': f'/tetes/{nom}/splats/{e.relative_to(R / "splats").as_posix() if e.is_file() else p.name}?{int(p.stat().st_mtime)}'})
    return {'nom': nom, 'seul': True, 'couches': couches, 'vues': [], 'maps': {}, 'liste_maps': [], 'sapiens': [], 'expressions': None, 'poils': None, 'corps': None, 'lumieres': None, 'regards': {},
            'transformation': {'echelle': [1, 1, 1], 'rotation_deg': [0, 0, 0], 'translation_m': [0, 0, 0], 'unite': 'm', 'formats': ['splats_ply']}, 'note': ''}


def principal():
    ap = argparse.ArgumentParser(); ap.add_argument('nom'); ap.add_argument('photos', nargs='+', type=Path); ap.add_argument('--config', type=Path, required=True); ap.add_argument('--principale'); a = ap.parse_args()
    C = json.loads(a.config.read_text(encoding='utf-8')); import splats_choix; L_ = splats_choix.demandes(C); t0 = time.time(); R = Path(_ch.SORTIE) / a.nom
    if not L_ or any(m not in SEULS for m in L_): sys.exit('un de ces moteurs a besoin de la camera : passer par tete.py')
    if (R / 'textures' / 'albedo.png').exists(): sys.exit('cette personne a deja un maillage : changer seulement ses splats')
    L = sorted((p.resolve() for p in a.photos), key=lambda p: p.name != a.principale)                      # tri stable : la principale d'abord
    vues = {'p' + hashlib.sha1(f'{p}|{p.stat().st_size}|{p.stat().st_mtime_ns}'.encode()).hexdigest()[:8]: p.as_posix() for p in L}      # meme empreinte que tete.py
    R.mkdir(parents=True, exist_ok=True); f = R / 'reglages.json'; avant = f.read_bytes() if f.exists() else None
    f.write_text(json.dumps({**C, 'forme': 'aucune', 'photos': [p.name for p in L], 'vues': vues, 'principale': next(iter(vues))}, indent=2, ensure_ascii=False), encoding='utf-8')
    bons = 0
    try:
        for m in L_:
            print(f'[{int(time.time() - t0):4d} s] tete en splats ({m}), sans maillage, photo {L[0].name}', flush=True); r = subprocess.run([sys.executable, '-I', '-u', '-X', 'utf8', *map(str, splats_choix.commande_creation(R, m, C))]); bons += not r.returncode
        if not bons: sys.exit('aucun moteur de splats n a abouti')
    except BaseException:                                              # echec ou arret : pas de tete vide dans la liste
        f.write_bytes(avant) if avant else f.unlink(missing_ok=True); raise
    print(f'[{int(time.time() - t0):4d} s] fini : {R}', flush=True)


if __name__ == '__main__':
    try: principal()
    except ValueError as e: sys.exit(str(e))

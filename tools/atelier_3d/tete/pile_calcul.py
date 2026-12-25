"""Calcule un calque de la pile et range son resultat. worker, -I.
usage : pile_calcul.py <dossier tete> <id du calque>
Les reglages et les entrees sont ceux du depart : si le calque est modifie pendant le calcul, il sera « changed » a la fin, sans rien perdre."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins; _sys.path.pop()
import json, shutil, subprocess, sys, time, uuid
from pathlib import Path
sys.path.append(str(Path(__file__).parent)); import moteurs, pile, splats_choix, topologie
T = Path(__file__).parent


def lance(*c):
    sys.stdout.flush(); r = subprocess.run([sys.executable, '-I', '-W', 'ignore', '-u', '-X', 'utf8', *map(str, c)], env={**_os.environ, 'PYTHONIOENCODING': 'utf-8'})
    if r.returncode: sys.exit(f'{Path(str(c[0])).stem} : calcul en échec (code {r.returncode})')


def camera_manquante(R, P, c):
    """FaceLift d'une tete sans mesh repris de l'ancien ecran : sa version dans la camera de la photo est faite maintenant, s'il est encore le nuage publie"""
    if not moteurs.sans_maillage(R): return False
    fait = False
    for u in c['utilise']:
        a, r = pile.entree(P, u)
        if not r or r['moteur'] != 'facelift' or r['fichiers'].get('camera'): continue
        p = pile.publies(R, 'facelift').get('nuage'); s = p and p.stat()
        if not p or r.get('publie') != [p.relative_to(R).as_posix(), s.st_size, s.st_mtime_ns]: continue
        f = pile.range_(R, splats_choix.source(R, 'facelift'))
        with pile.ouverte(R) as Q: pile.resultat(pile.trouve(Q, a['id'], True), r['id'])['fichiers']['camera'] = f
        fait = True
    return fait


def calcule(R, i, lance=lance):
    R = Path(R).resolve(); t0 = time.time(); pile.abrite(R); P = pile.lit(R); c = pile.trouve(P, i); s, m, o = c['sorte'], c['moteur'], c['reglages']; rep = pile.repere(R)
    if s in pile.FIXES: raise ValueError('ce calque se calcule encore dans l’ancien écran')
    if camera_manquante(R, P, c): P = pile.lit(R); c = pile.trouve(P, i)
    S = pile.sources(R, P, c); r = {'id': uuid.uuid4().hex[:12], 'moteur': m, 'reglages': o, 'masque': c.get('masque'), 'repere': rep, 'entrees': {k: x for k, (x, _) in S.items()}, 'pose': pile.pose(m)}; F = {k: str(p) for k, (_, p) in S.items() if p}
    D = R / 'pile/travail'; shutil.rmtree(D, ignore_errors=True); D.mkdir(parents=True)
    try:
        if s == 'splats':
            avant = {k: p.stat().st_mtime_ns for k, p in pile.publies(R, m).items()}
            lance(T / ('splats_choix.py' if m in splats_choix.METHODES else 'moteurs.py'), R, m, json.dumps(o))
            if m in moteurs.POSES and moteurs.sans_maillage(R) and pile.publies(R, m): splats_choix.source(R, m)      # version dans la camera de la photo, pour les melanges
            N = pile.publies(R, m)
            if not N or N['nuage'].stat().st_mtime_ns == avant.get('nuage'): raise ValueError('le moteur n’a pas donné de splats')
            st = N['nuage'].stat(); r['publie'] = [N['nuage'].relative_to(R).as_posix(), st.st_size, st.st_mtime_ns]
        elif s == 'topologie':
            lance(T / 'topologie.py', R, m, D / 'sortie', json.dumps(o), *([F['source']] if 'source' in F else [])); N = topologie.fichiers(D / 'sortie', m)
            if not N: raise ValueError('le calcul n’a rien écrit')
        else:
            f = D / ('mesh.glb' if s == 'splats_mesh' else f'{splats_choix.METHODES[m][1][0]}.ply')
            if s == 'fusion':
                k = c.get('masque'); q = pile.chemin(R, k) if k else None
                if k and not q: raise ValueError('le masque de ce calque manque')
                lance(T / 'splats_fusion.py', R, F['base'], F['visage'], f, json.dumps({**o, 'masque': str(q) if q else ''}))
            elif s == 'net': lance(T / 'splats_net.py', F['source'], f, json.dumps(o))
            elif s == 'tete_corps': lance(T / 'splats_corps.py', R, F['source'], f, json.dumps(o))
            else: lance(T / 'splats_mesh.py', R, F['source'], f, json.dumps(o))
            N = {'mesh' if s == 'splats_mesh' else 'nuage': f}
            if f.with_suffix('.json').is_file() and s == 'splats_mesh': N['infos'] = f.with_suffix('.json')
            if not f.is_file(): raise ValueError('le calcul n’a rien écrit')
        r['fichiers'] = {k: pile.range_(R, p) for k, p in N.items()}; r.update(date=time.time(), secondes=round(time.time() - t0)); pile.ajoute_resultat(R, i, r)
    finally: shutil.rmtree(D, ignore_errors=True)
    print(f'OK calque « {c["nom"]} » en {r["secondes"]} s'); return r


if __name__ == '__main__':
    try: calcule(sys.argv[1], sys.argv[2])
    except ValueError as e: sys.exit(str(e))

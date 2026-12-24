"""Splats d'une tete deja faite, methode et corrections au choix dans l'atelier. worker, -I.
usage : splats_choix.py <dossier tete> <methode> [options json]   ecrit splats/<fichier>.ply et garde les options dans splats/choix.json
Rien d'autre n'est recalcule : la forme, les textures et les autres methodes ne bougent pas."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, subprocess, os, time, uuid, shutil, hashlib
from pathlib import Path
sys.path.append(str(Path(__file__).parent)); import moteurs
T = Path(__file__).parent; W = sys.executable
# methode : (fichiers, couche du studio) ; nom, texte et parametres sont dans moteurs.py
_F = {'avatar': (['avatar_photo'], 'avatar photo'), 'sapiens': (['tete_sapiens', 'comble_flame'], 'splats Sapiens2'), 'sharp': (['tete_sharp'], 'splats SHARP'),
      'hybride': (['tete_hybride'], 'splats hybrides'), 'match': (['tete_match'], 'splats MATCH')}
METHODES = {m: (moteurs.MOTEURS[m]['nom'], f, c, moteurs.MOTEURS[m]['texte']) for m, (f, c) in _F.items()}


def options(m, o, preset=None):
    cles = {p['cle'] for p in moteurs.MOTEURS[m]['parametres']}       # une cle d'un autre moteur ou d'une ancienne page est ignoree
    return moteurs.valeurs(m, {k: x for k, x in (o or {}).items() if k in cles}, preset)


def empreinte(p):
    p = Path(p)
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
    return {'sha256': h.hexdigest(), 'octets': p.stat().st_size}


def manifeste(D, m, o, sources, dependances):
    """Manifeste v1 : sorties dérivées, jamais présentées comme natives."""
    fichiers = sorted(p for p in D.iterdir() if p.is_file() and p.name != 'generation.json')
    j = {'schema': 1, 'id': D.name, 'moteur': m, 'date': time.time(),
         'valeurs': o, 'dependances': dependances, 'parents': [],
         'niveau': 'derive', 'repere': 'camera_principale_opencv', 'unite': 'm',
         'sources': sources, 'sorties': [p.name for p in fichiers],
         'integrite': {p.name: empreinte(p) for p in fichiers}}
    tmp = D / 'generation.json.tmp'
    tmp.write_text(json.dumps(j, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, D / 'generation.json')
    return j


def verifier_generation(R, m, identifiant):
    """Contrôle explicite, sans écriture ni activation. Les anciens manifestes restent inconnus."""
    if m not in METHODES or len(identifiant) != 32 or any(x not in '0123456789abcdef' for x in identifiant):
        raise ValueError('generation inconnue')
    D = Path(R) / 'splats' / 'generations' / m / identifiant
    j = json.loads((D / 'generation.json').read_text(encoding='utf-8'))
    if j.get('schema') != 1:
        return {'integrite': 'inconnue', 'sources': 'inconnues', 'activation': False}
    if j.get('id') != identifiant or j.get('moteur') != m:
        raise ValueError('manifeste incoherent')
    def conforme(p, attendu):
        try:
            return empreinte(p) == {k: attendu[k] for k in ('sha256', 'octets')}
        except (OSError, KeyError, TypeError):
            return False
    sorties = j.get('sorties', [])
    I = j.get('integrite', {})
    erreurs = [n for n in sorties if not isinstance(n, str) or Path(n).name != n or not conforme(D / n, I.get(n, {}))]
    if METHODES[m][1][0] + '.ply' not in sorties: erreurs.append('sortie principale absente')
    S = j.get('sources', {})
    changements = [k for k, v in S.items() if not conforme(v.get('chemin', ''), v)]
    complet = all(k in S for k in ('camera', 'forme', 'reglages')) and any(k.startswith('photo:') for k in S)
    return {'integrite': 'alteree' if erreurs else 'verifiee',
            'sources': 'modifiees' if changements else 'identiques' if complet else 'inconnues',
            'sorties_invalides': erreurs, 'sources_modifiees': changements,
            'activation': False}  # identité des fichiers != compatibilité spatiale démontrée


def generations(R, m):
    """Inventaire des générations terminées, sans activer ni modifier leurs fichiers."""
    if m not in METHODES: raise ValueError('moteur inconnu')
    D = Path(R) / 'splats' / 'generations' / m
    L = []
    for p in D.glob('*/generation.json'):
        try:
            j = json.loads(p.read_text(encoding='utf-8'))
            if j.get('moteur') != m: continue
            sorties = [{'nom': n, 'octets': (p.parent / n).stat().st_size}
                       for n in j.get('sorties', []) if isinstance(n, str) and Path(n).name == n and (p.parent / n).is_file()]
            if not any(s['nom'] == METHODES[m][1][0] + '.ply' for s in sorties): continue
            L.append({'id': p.parent.name, 'date': j.get('date', p.stat().st_mtime),
                      'valeurs': j.get('valeurs', {}), 'sorties': sorties})
        except (OSError, ValueError, TypeError): continue
    return sorted(L, key=lambda x: (x['date'], x['id']), reverse=True)


def etat(R):
    j = R / 'splats/choix.json'; g = {**(json.loads(j.read_text(encoding='utf-8')) if j.exists() else {}), **moteurs.gardes(R)}
    return [moteurs.fiche(m, moteurs.relu(m, g.get(m))) | {'couche': c, 'generations': generations(R, m), 'fait': (R / 'splats' / f'{f[0]}.ply').exists()} for m, (n, f, c, t) in METHODES.items()]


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

    def sharp(c, marge=.25):
        J = dict(photo=ph[pr].as_posix(), cam=cam.as_posix(), focale=float(np.load(cam)['K'][0, 0]), sortie=SP.as_posix(), conformer=c, scene=False, marge=marge); (SP / 'travail.json').write_text(json.dumps(J)); lance('-u', T / 'sharp_tete.py', SP / 'travail.json')

    def sapiens(c, comble, pas=2, corrections=None):
        J = dict(sapiens=(raw / pr / 'sapiens_raw_0.npz').as_posix(), cam=cam.as_posix(), sortie=SP.as_posix(), conformer=c, combler=comble, orientes=True, pas=pas, albedo=(R / 'textures/albedo.png').as_posix(), flame_uv=(RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'))
        if corrections is not None:
            for cle in ('net', 'net_saut', 'conformer_peau_seule', 'lisse', 'rampe', 'rampe_lisse', 'normale_mm', 'volants', 'rasant', 'points_comble'):
                J[cle] = corrections[cle]
            if corrections['limiter_etirement']: J['etirement_max'] = corrections['etirement_max']
        (SP / 'travail_sapiens.json').write_text(json.dumps(J), encoding='utf-8')
        if not comble: (SP / 'comble_flame.ply').unlink(missing_ok=True)
        lance(T / 'sapiens_splats.py', SP / 'travail_sapiens.json')

    actif = SP
    if m in ('sharp', 'sapiens', 'hybride'):
        SP = actif / 'generations' / m / uuid.uuid4().hex
        SP.mkdir(parents=True)
    sources = {}
    if m in ('sharp', 'sapiens', 'hybride'):
        entrees = {'camera': cam, 'forme': raw / 'forme.json', 'reglages': R / 'reglages.json'}
        entrees.update({f'photo:{v}': p for v, p in ph.items() if p})
        if m != 'sharp': entrees.update(pointmap=raw / pr / 'sapiens_raw_0.npz', albedo=R / 'textures/albedo.png')
        sources = {k: {'chemin': str(p), **empreinte(p)} for k, p in entrees.items() if Path(p).is_file()}
    faits = {m: o}
    if m == 'avatar':
        if o['detail']: lance(T / 'avatar_photo.py', R, o['resolution'], f"pas={o['pas']}", *([] if o['agrandir'] else ['sans-agrandir']))
        else: lance(T / 'avatar_flex.py', R, o['pas']); lance(T / 'avatar_brut.py', R)
    elif m == 'sharp': sharp(o['force_calage'] if o['caler'] else 0., o['marge'])
    elif m == 'sapiens': sapiens(o['force_calage'] if o['caler'] else 0., o['combler'], o['pas'], o)
    elif m == 'match': lance(T / 'splats_match.py', R, *(['miroir'] if o['miroir'] else []))
    else:
        sharp(.7); sapiens(.7, True); peau = 'maillage' if o['maillage'] else 'sapiens'
        if o['maillage']: lance(T / 'surfels_maillage.py', SP, json.dumps({'points': o['points'], 'dense': o['dense'], 'yeux_maillage': False, 'coque_mm': o['coque_mm']}))
        lance(T / 'splats_hybride.py', SP, 'sharp' if o['cheveux_sharp'] else 'sapiens', peau)
        if o['couleur'] and o['iterations_couleur'] and len(fo['vues']) > 1:
            b = SP / 'tete_hybride_brut.ply'; b.unlink(missing_ok=True); (SP / 'tete_hybride.ply').rename(b)
            try: lance(T / 'optim_splats.py', R, b, SP / 'tete_hybride.ply', json.dumps({'iters': o['iterations_couleur'], 'deplacement': False, 'tailles': False, 'lr_couleur': o['lr_couleur'], 'poids_maitre': 5, 'photos': {v: p.as_posix() for v, p in ph.items() if p}}))
            finally:
                if (SP / 'tete_hybride.ply').exists(): pass
                else: b.rename(SP / 'tete_hybride.ply')
    if m in ('sharp', 'sapiens', 'hybride'):
        sorties = {
            'sharp': ('tete_sharp.ply', 'tete_sharp_brut.ply', 'controle_sharp.json', 'travail.json'),
            'sapiens': ('tete_sapiens.ply', 'tete_sapiens_classe.npy', 'controle_sapiens.json', 'travail_sapiens.json'),
            'hybride': ('tete_hybride.ply', 'tete_hybride_source.npy'),
        }[m]
        if m == 'sapiens' and o['combler']: sorties += ('comble_flame.ply',)
        for nom in sorties:
            if not (SP / nom).is_file(): raise RuntimeError(f'Sortie manquante : {nom}')
        manifeste(SP, m, o, sources, {'sharp': {'force_calage': .7, 'marge': .25}, 'sapiens': {'force_calage': .7, 'combler': True, 'pas': 2}} if m == 'hybride' else {})
        for nom in sorties:
            tmp = actif / (nom + '.tmp-' + uuid.uuid4().hex)
            shutil.copy2(SP / nom, tmp); os.replace(tmp, actif / nom)
        if m == 'sapiens' and not o['combler']:
            (actif / 'comble_flame.ply').unlink(missing_ok=True)
            (R / 'studio' / 'comble_flame.splat').unlink(missing_ok=True)
        SP = actif
    j = SP / 'choix.json'; g = json.loads(j.read_text(encoding='utf-8')) if j.exists() else {}; j.write_text(json.dumps({**g, **faits}, indent=1), encoding='utf-8'); print(f'OK splats {METHODES[m][0]} en {time.time() - t0:.0f} s')

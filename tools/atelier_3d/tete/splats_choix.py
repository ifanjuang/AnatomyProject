"""Splats d'une tete deja faite, methode et corrections au choix dans l'atelier. worker, -I.
usage : splats_choix.py <dossier tete> <methode> [options json]   ecrit splats/<fichier>.ply et garde les options dans splats/choix.json
Rien d'autre n'est recalcule : la forme, les textures et les autres methodes ne bougent pas."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, subprocess, os, time, uuid, shutil
from pathlib import Path
sys.path.append(str(Path(__file__).parent)); import moteurs, nuage_libre, formes_libres
T = Path(__file__).parent; W = sys.executable
# methode : (fichiers, couche du studio) ; nom, texte et parametres sont dans moteurs.py
_F = {'avatar': (['avatar_photo'], 'avatar photo'), 'sapiens': (['tete_sapiens', 'comble_flame'], 'splats Sapiens2'), 'sapiens1': (['tete_sapiens', 'comble_flame'], 'splats Sapiens2'), 'sharp': (['tete_sharp'], 'splats SHARP'),
      'hybride': (['tete_hybride'], 'splats hybrides'), 'match': (['tete_match'], 'splats MATCH'), 'fusion': (['tete_fusion'], 'splats fusion'), 'net': (['tete_net'], 'splats nets'), 'tete_corps': (['tete_corps'], 'tete et corps en splats')}
MIX = ('fusion', 'net', 'tete_corps')                                  # partent d'autres splats deja faits
SOURCES = {'avatar': 'avatar_photo', 'sapiens': 'tete_sapiens', 'sharp': 'tete_sharp', 'match': 'tete_match', 'facelift': 'tete_facelift', 'orbite360': 'tete_orbite360', 'fusion': 'tete_fusion', 'net': 'tete_net'}


def source(R, m):
    """nuage deja fait, dans la camera de la photo principale"""
    f = Path(R) / 'splats' / f'{SOURCES[m]}.ply'
    if not f.is_file(): raise ValueError(f'{moteurs.MOTEURS[m]["nom"]} n’est pas encore créé pour cette personne')
    if m not in moteurs.POSES or not moteurs.sans_maillage(R): return f
    S = Path(R) / 'splats/externe' / m / 'sortie'; g = S / f'{SOURCES[m]}_camera.ply'      # sans mesh, ces nuages sont montres redresses : pose ici sur la photo
    if not g.is_file() or g.stat().st_mtime < f.stat().st_mtime: lance(T / moteurs.POSEURS[m], 'pose', R, S, moteurs.installation(m)[0], g.name)
    return g
METHODES = {m: (moteurs.MOTEURS[m]['nom'], f, c, moteurs.MOTEURS[m]['texte']) for m, (f, c) in _F.items()}

A_LA_CREATION = ('non', 'avatar', 'facelift', 'orbite360', 'sapiens', 'sapiens1', 'sharp_natif', 'match', 'hybride', 'lam', 'cap4d', 'uika', 'iga', 'gagavatar', 'worldmirror', 'worldmirror3', 'lhmpp', 'disco4d', 'persona', 'faceanything', 'uvfacefusion', 'vggtface')      # moteurs de la tete en splats, choisis avant de creer la tete
AVEC_MAILLAGE = ('hybride',)                                          # sa peau vient du maillage texture


def a_la_creation():
    return [{**moteurs.fiche(m, moteurs.valeurs(m)), 'seul': m not in AVEC_MAILLAGE, 'genre': (nuage_libre.SORTIES.get(m) or ('tete',))[0], 'sortie': (formes_libres.SORTIES.get(m) or ('gs',))[0], 'pret': not moteurs.MOTEURS[m]['externe'] or not moteurs.manque(m)} for m in A_LA_CREATION[1:]]


MESH_PLUS = ('faceanything', 'worldmirror3', 'uvfacefusion', 'vggtface', 'spark', 'pshuman', 'up2you', 'etchx')      # autres sorties de forme, faites a part : la tete garde son maillage


def mesh_plus(): return [{**moteurs.fiche(m, moteurs.valeurs(m)), 'pret': not moteurs.manque(m)} for m in MESH_PLUS]


def mesh_demandes(C): return [m for m in MESH_PLUS if m in str(C.get('mesh_plus') or '').split(',')]


def demandes(C):
    """moteurs voulus a la creation, le principal d'abord ; les deux Sapiens2 ecrivent le meme fichier : le premier l'emporte"""
    p = C.get('splats_moteur') or ('avatar' if C.get('avatar_photo') else 'non'); L = [m for m in dict.fromkeys([p, *str(C.get('splats_plus') or '').split(',')]) if m in A_LA_CREATION[1:]]
    return [m for i, m in enumerate(L) if not (m.startswith('sapiens') and any(x.startswith('sapiens') for x in L[:i]))]


def reglages_creation(j):
    """reglages par moteur choisis avant la creation : verifies, et seulement ceux qui changent du depart"""
    if not isinstance(j, dict): raise ValueError('réglages des moteurs illisibles')
    G = {}
    for m, o in j.items():
        if m not in (*A_LA_CREATION[1:], *MESH_PLUS): continue
        d, v = moteurs.valeurs(m), options(m, o)
        if e := {k: x for k, x in v.items() if x != d[k]}: G[m] = e
    return G


def commande_creation(R, m, C=None):
    """arguments du worker pour faire les splats d'une tete qui vient d'etre creee, avec les reglages de depart"""
    v = dict(((C or {}).get('splats_reglages') or {}).get(m) or {})
    if not moteurs.MOTEURS[m]['externe']: return [T / 'splats_choix.py', R, m, *([json.dumps(v)] if v else [])]
    p = next((p for p in moteurs.MOTEURS[m]['parametres'] if p['cle'] == 'photos'), None)
    if p and 'corps' in p.get('choix', ()):                                # moteur de corps sans photo « Corps » : la photo principale
        try: corps = json.loads((Path(R) / 'reglages.json').read_text(encoding='utf-8')).get('photos_corps')
        except (OSError, ValueError): corps = None
        if not corps: v['photos'] = 'principale'
    return [T / 'moteurs.py', R, m, json.dumps(v)]


def options_mesh(v):
    """reglages de « splats en mesh », ramenes dans leurs limites"""
    v = v or {}; t = int(v.get('texture', 4096))
    return {'triangles': min(500000, max(2000, int(v.get('triangles', 60000)))), 'finesse_mm': min(8., max(1., float(v.get('finesse_mm', 2)))), 'texture': t if t in (1024, 2048, 4096, 8192) else 4096, 'morceau': bool(v.get('morceau', True)), 'uv': 'morceaux' if v.get('uv') == 'morceaux' else 'continue'}


def options(m, o, preset=None):
    cles = {p['cle'] for p in moteurs.MOTEURS[m]['parametres']}       # une cle d'un autre moteur ou d'une ancienne page est ignoree
    return moteurs.valeurs(m, {k: x for k, x in (o or {}).items() if k in cles}, preset)


import generations as registre_generations
from generations import empreinte


def manifeste(D, m, o, sources, dependances):
    # Les groupes sont déclarés par le worker, jamais déduits du seul suffixe.
    groupes = {
        'sharp': [('corrige', 'gs_statique', ['tete_sharp.ply']),
                  ('reference', 'gs_statique', ['tete_sharp_brut.ply'])],
        'sapiens': [('surface', 'gs_statique', ['tete_sapiens.ply', 'tete_sapiens_classe.npy'])],
        'sapiens1': [('surface', 'gs_statique', ['tete_sapiens.ply', 'tete_sapiens_classe.npy']),
                    ('complement', 'gs_complement', ['comble_flame.ply'])],
        'hybride': [('fusion', 'gs_statique', ['tete_hybride.ply', 'tete_hybride_source.npy']),
                    ('reference', 'gs_statique', ['tete_hybride_brut.ply'])],
    }
    ressources = [{'id': identifiant, 'type': type_, 'artefacts': fichiers,
                   'repere': 'camera_principale_opencv', 'unite': 'm',
                   'temporalite': 'statique'}
                  for identifiant, type_, fichiers in groupes.get(m, [])
                  if all((D / n).is_file() for n in fichiers)]
    return registre_generations.manifeste(D, m, o, sources, dependances,
                                          repere='camera_principale_opencv', unite='m',
                                          ressources=ressources)


def verifier_generation(R, m, identifiant):
    if m not in METHODES: raise ValueError('moteur inconnu')
    D = Path(R) / 'splats' / 'generations' / m / identifiant
    return registre_generations.verifier_generation(
        D, m, identifiant, sorties_requises=(METHODES[m][1][0] + '.ply',),
        sources_requises=('camera', 'forme', 'reglages'))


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
                      'valeurs': j.get('valeurs', {}), 'sorties': sorties,
                      'ressources': j.get('ressources', []), 'affichee': affichee(Path(R), m, p.parent)})
        except (OSError, ValueError, TypeError): continue
    return sorted(L, key=lambda x: (x['date'], x['id']), reverse=True)


def reprendre(R, m, identifiant):
    """Remet une génération conservée comme résultat affiché, sans calcul. Les autres générations restent."""
    R = Path(R)
    if not isinstance(identifiant, str) or len(identifiant) != 32 or any(x not in '0123456789abcdef' for x in identifiant): raise ValueError('génération inconnue')
    if m in moteurs.POSES: return moteurs.reprendre(R, m, identifiant)
    if m not in METHODES: raise ValueError('moteur inconnu')
    SP = R / 'splats'; D = SP / 'generations' / m / identifiant
    if not (D / 'generation.json').is_file(): raise ValueError('génération inconnue')
    j = registre_generations.reprenable(D, m, identifiant)
    if METHODES[m][1][0] + '.ply' not in j['sorties']: raise ValueError('génération incomplète')
    for n in j['sorties']:
        tmp = SP / (n + '.tmp-' + uuid.uuid4().hex); os.utime(D / n); shutil.copy2(D / n, tmp); os.replace(tmp, SP / n)      # date du jour des deux cotes : une note de ressemblance plus ancienne ne vaut plus
    if m in ('sapiens', 'sapiens1') and 'comble_flame.ply' not in j['sorties']:
        (SP / 'comble_flame.ply').unlink(missing_ok=True); (R / 'studio/comble_flame.splat').unlink(missing_ok=True)
    for f in METHODES[m][1]: (R / 'studio' / f'{f}.splat').unlink(missing_ok=True)      # refait par l'export du studio
    (R / 'studio' / f'{R.name}.glb').unlink(missing_ok=True)
    c = SP / 'choix.json'; g = json.loads(c.read_text(encoding='utf-8')) if c.exists() else {}
    g[m] = j['valeurs']; g.update({'sapiens': {'sapiens1': None}, 'sapiens1': {'sapiens': None}}.get(m, {})); c.write_text(json.dumps(g, indent=1), encoding='utf-8')
    return j['valeurs']


def affichee(R, m, D):
    """la génération D est-elle celle affichée ? copie datée comme l'original"""
    a, b = R / 'splats' / f'{METHODES[m][1][0]}.ply', D / f'{METHODES[m][1][0]}.ply'
    return a.is_file() and b.is_file() and (a.stat().st_size, int(a.stat().st_mtime)) == (b.stat().st_size, int(b.stat().st_mtime))


def etat(R):
    j = R / 'splats/choix.json'; faits = json.loads(j.read_text(encoding='utf-8')) if j.exists() else {}; g = {**faits, **moteurs.gardes(R)}
    qui = 'sapiens' if 'affiner' in (faits.get('sapiens') or {}) else 'sapiens1'      # les deux versions de Sapiens2 ecrivent le meme fichier : seule la derniere calculee est faite
    return [moteurs.fiche(m, moteurs.relu(m, g.get(m))) | {'couche': c, 'generations': generations(R, m), 'fait': (R / 'splats' / f'{f[0]}.ply').exists() and (m not in ('sapiens', 'sapiens1') or m == qui)} for m, (n, f, c, t) in METHODES.items()]


def notes(R):
    """ressemblance mesuree par comparer_methodes.py : {cle: {face: note de visage sur la photo la mieux notee, autres: moyenne des autres photos}} ; une note plus vieille que sa methode est oubliee"""
    j = R / 'controle/methodes.json'
    if not j.exists(): return {}
    D = json.loads(j.read_text(encoding='utf-8')); t = j.stat().st_mtime; e = {x['cle']: x for x in etat(R)}; N = {}
    for r in D.values():
        c = next(iter(r.values())).get('cle'); v = [q['identite'] for q in r.values() if q.get('identite') is not None]
        if c == 'sapiens' and not e['sapiens']['fait']: c = 'sapiens1'
        f = R / 'splats' / f'{METHODES[c][1][0]}.ply' if c in METHODES else R / 'splats' / f'{moteurs.POSES[c][0]}.ply' if c in moteurs.POSES else R / 'textures/albedo.png'
        if v and f.exists() and f.stat().st_mtime < t: N[c] = dict(face=max(v), autres=round((sum(v) - max(v)) / (len(v) - 1), 2) if len(v) > 1 else None)
    return N


def effacer(R):
    """splats faits a la demande : ils n'iraient plus avec une tete refaite"""
    SP = R / 'splats'; j = SP / 'choix.json'
    for m in moteurs.POSES: moteurs.retire_pose(R, m)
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

    if not (R / 'textures/albedo.png').is_file():                        # splats seuls : pas de texture pour completer l'arriere
        if m in AVEC_MAILLAGE: sys.exit('ce moteur a besoin du maillage')
        if 'combler' in o: o['combler'] = False
    actif = SP
    if m in ('sharp', 'sapiens', 'sapiens1', 'hybride'):
        SP = actif / 'generations' / m / uuid.uuid4().hex
        SP.mkdir(parents=True)
    sources = {}
    if m in ('sharp', 'sapiens', 'sapiens1', 'hybride'):
        entrees = {'camera': cam, 'forme': raw / 'forme.json', 'reglages': R / 'reglages.json'}
        entrees.update({f'photo:{v}': p for v, p in ph.items() if p})
        if m == 'sapiens': entrees.update({f'pointmap:{v}': raw / v / 'sapiens_raw_0.npz' for v in ph})
        elif m != 'sharp': entrees.update(pointmap=raw / pr / 'sapiens_raw_0.npz', albedo=R / 'textures/albedo.png')
        sources = {k: {'chemin': str(p), **empreinte(p)} for k, p in entrees.items() if Path(p).is_file()}
    faits = {m: o}
    if m == 'avatar':
        if o['detail']: lance(T / 'avatar_photo.py', R, o['resolution'], f"pas={o['pas']}", *([] if o['agrandir'] else ['sans-agrandir']))
        else: lance(T / 'avatar_flex.py', R, o['pas']); lance(T / 'avatar_brut.py', R)
    elif m == 'sharp':
        sharp(o['force_calage'] if o['caler'] else 0., o['marge'])
        if o['definition']: lance(T / 'splats_detail.py', SP, 3, 'detail'); os.replace(SP / 'tete_sharp_detail.ply', SP / 'tete_sharp.ply')
    elif m == 'sapiens': lance(T / 'sapiens_multi.py', R, json.dumps(o), SP); faits['sapiens1'] = None
    elif m == 'sapiens1': sapiens(o['force_calage'] if o['caler'] else 0., o['combler'], o['pas'], o); faits['sapiens'] = None
    elif m in MIX:
        try: E = [source(R, o[k]) for k in (('base', 'visage') if m == 'fusion' else ('source',))]
        except ValueError as e: sys.exit(str(e))
        tmp = SP / f'tete_{m}.partiel'; c = {k: x for k, x in o.items() if k not in ('base', 'visage', 'source')}
        lance(*([T / 'splats_fusion.py', R, *E] if m == 'fusion' else [T / 'splats_net.py', *E] if m == 'net' else [T / 'splats_corps.py', R, *E]), tmp, json.dumps(c)); os.replace(tmp, SP / f'{METHODES[m][1][0]}.ply')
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
    if m in ('sharp', 'sapiens', 'sapiens1', 'hybride'):
        sorties = {
            'sharp': ('tete_sharp.ply', 'tete_sharp_brut.ply', 'controle_sharp.json', 'travail.json'),
            'sapiens': ('tete_sapiens.ply', 'tete_sapiens_classe.npy', 'controle_sapiens.json'),
            'sapiens1': ('tete_sapiens.ply', 'tete_sapiens_classe.npy', 'controle_sapiens.json', 'travail_sapiens.json'),
            'hybride': ('tete_hybride.ply', 'tete_hybride_source.npy'),
        }[m]
        if m == 'sapiens1' and o['combler']: sorties += ('comble_flame.ply',)
        for nom in sorties:
            if not (SP / nom).is_file(): raise RuntimeError(f'Sortie manquante : {nom}')
        manifeste(SP, m, o, sources, {'sharp': {'force_calage': .7, 'marge': .25}, 'sapiens': {'force_calage': .7, 'combler': True, 'pas': 2}} if m == 'hybride' else {})
        for nom in sorties:
            tmp = actif / (nom + '.tmp-' + uuid.uuid4().hex)
            shutil.copy2(SP / nom, tmp); os.replace(tmp, actif / nom)     # copie : les calculs suivants récrivent ces fichiers en place
        if m == 'sapiens' or m == 'sapiens1' and not o['combler']:
            (actif / 'comble_flame.ply').unlink(missing_ok=True)
            (R / 'studio' / 'comble_flame.splat').unlink(missing_ok=True)
        registre_generations.purge(SP.parent, proteger=(SP.name,))
        SP = actif
    j = SP / 'choix.json'; g = json.loads(j.read_text(encoding='utf-8')) if j.exists() else {}; j.write_text(json.dumps({**g, **faits}, indent=1), encoding='utf-8'); print(f'OK splats {METHODES[m][0]} en {time.time() - t0:.0f} s')

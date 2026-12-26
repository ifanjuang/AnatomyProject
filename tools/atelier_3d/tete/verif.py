"""Verification avant lancement : dependances absentes, entrees manquantes, parametres hors bornes ou contradictoires, machine.
verifie(<dossier tete>, <moteur>, valeurs) -> {erreurs: [...], avertissements: [...]} ; ne leve pas, ne lance rien.
Les erreurs empechent le lancement ; les avertissements signalent sans bloquer. Elle ne prouve pas que le moteur marchera."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; import moteurs, diagnostic, memoire; _sys.path.pop()
import json, shutil, sys
from pathlib import Path
from urllib.parse import urlparse

DISQUE_MIN_GO, GPU_MIN_MO = 10, 4000; RESERVE_MIN_MO = 24 * 1024        # seuils d'alerte indicatifs, non mesures moteur par moteur
# reglage sans effet quand un autre est coupe : (moteur, parametre ignore, parametre qui commande)
IGNORES = [('sharp', 'force_calage', 'caler'), ('sapiens1', 'force_calage', 'caler'), ('sapiens1', 'points_comble', 'combler'), ('sapiens1', 'etirement_max', 'limiter_etirement'),
           ('sapiens1', 'rampe_lisse', 'rampe'), ('sapiens1', 'net_saut', 'net'), ('avatar', 'agrandir', 'detail'), ('avatar', 'resolution', 'detail'),
           ('hybride', 'iterations_couleur', 'couleur'), ('hybride', 'lr_couleur', 'couleur'), ('hybride', 'points', 'maillage'), ('hybride', 'dense', 'maillage'), ('hybride', 'coque_mm', 'maillage')]
# chemins qui peuvent ne pas exister encore (le moteur les cree ou les telecharge)
CHEMINS_LIBRES = {('artifixer', 'donnees')}


def valeurs_une_a_une(m, o):
    """toutes les valeurs refusees, pas seulement la premiere ; les refusees sont remplacees par le defaut"""
    P = {p['cle']: p for p in moteurs.MOTEURS[m]['parametres']}; bons, E = {}, []
    for k, x in (o or {}).items():
        if k not in P: E.append(f'Paramètre inconnu : {k}'); continue
        try: bons[k] = moteurs.valeurs(m, {k: x})[k]
        except (ValueError, TypeError) as e: E.append(str(e) if str(e).startswith(P[k]['nom']) else f'{P[k]["nom"]} : valeur refusée ({x!r})')
    return moteurs.valeurs(m, bons), E


def combinaisons(m, v):
    """(erreurs, avertissements) des reglages entre eux"""
    P = {p['cle']: p for p in moteurs.MOTEURS[m]['parametres']}; E, A = [], []
    for moteur, ignore, commande in IGNORES:
        if moteur == m and ignore in P and commande in P and not v[commande] and v[ignore] != P[ignore]['defaut']:
            A.append(f'« {P[ignore]["nom"]} » sera sans effet : « {P[commande]["nom"]} » est coupé ou à zéro.')
    if m == 'uika' and not v['save_video'] and not v['save_frames']: E.append('Aucune sortie demandée : activer la vidéo ou les images.')
    if m == 'orbite':
        if v['angle_finale'] and not v['photo_finale']: A.append('Angle de la photo finale sans photo finale : ignoré.')
        if v['maillage'] and not v['camera']: A.append('Maillage choisi sans caméra : le cadrage de la photo ne sera pas repris.')
    if m == 'lam' and not v['save_ply']: A.append('Sans export PLY, la sortie ne pourra pas être comparée au banc.')
    if m == 'cap4d' and not v['export_ply']: A.append('Sans export PLY, la sortie ne pourra pas être comparée au banc.')
    if m == 'sipp' and urlparse(v['url']).hostname not in ('127.0.0.1', 'localhost', '::1'): E.append('SIPP : seule une adresse de ce poste est acceptée (les photos ne doivent pas sortir).')
    if m == 'orbite' and urlparse(v['comfy']).hostname not in ('127.0.0.1', 'localhost', '::1'): A.append('ComfyUI n’est pas sur ce poste : la photo de la personne sera envoyée à cette machine.')
    if m in ('gtavatar', 'persona', 'disco4d') and sys.platform == 'win32': A.append(f'{moteurs.MOTEURS[m]["nom"]} : essayé par ses auteurs sous Linux seulement ; sous Windows, prévoir un échec ou WSL2.')
    if m == 'gsavatar': A.append('GaussianAvatar : essayé ici sur une vidéo de synthèse seulement. Une personne seule, qui tourne sur elle-même, lumière fixe ; les images sont copiées dans la sortie du moteur.')
    if m == 'webavatar': A.append('WebAvatar : aucune instruction Windows dans leur dépôt. Si la grille de poids manque, elle est calculée et écrite dans le dossier du sujet (exécutable PointInterpolant à compiler).')
    if m in ('persona', 'disco4d'): A.append('La photo est copiée dans le dossier du moteur et y reste : la supprimer après l’essai.')
    return E, A


def chemins_saisis(m, v):
    base = moteurs.installation(m)[0] if moteurs.MOTEURS[m]['externe'] else None; E = []
    if m == 'spark': base = base / 'MultiFLARE'
    for p in moteurs.MOTEURS[m]['parametres']:
        x = v[p['cle']]
        if p['type'] != 'chemin' or not x or (m, p['cle']) in CHEMINS_LIBRES: continue
        if not Path(x).exists() and not (base and (base / x).exists()): E.append(f'{p["nom"]} : introuvable ({x})')
    return E


def entrees(R, m, v):
    """ce que la personne doit deja avoir"""
    R = Path(R); E, A = [], []
    try: rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return [f'Personne inconnue ou réglages illisibles : {R.name}'], []
    if moteurs.sans_maillage(R):                                         # splats seuls : la photo suffit a FaceLift, les autres partent des cameras de la tete
        from splats_seuls import SEULS
        import splats_choix; bake = next(R.glob('travail/9F-bake-uv-*'), None)
        if m in SEULS: return [], []
        if m not in splats_choix.METHODES or m in splats_choix.AVEC_MAILLAGE: return ['Tête en splats seuls : ce moteur a besoin du maillage (« Ajouter le maillage »).'], []
        return ([] if bake and (bake / 'forme.json').is_file() else ['Caméras pas encore calculées : coche ce moteur à l’étape Photos, puis « Recalculer » (environ 4 min).']), []
    bake = next(R.glob('travail/9F-bake-uv-*'), None)
    if bake is None or not (bake / 'forme.json').is_file(): return ['La tête n’est pas encore calculée : lancer d’abord la création (étape Photos).'], []
    if moteurs.MOTEURS[m]['externe']:
        if v.get('photos') == 'corps' and not [p for p in rg.get('photos_corps') or [] if Path(p).is_file()]: E.append('Aucune photo « Corps » présente : en ajouter une, ou choisir « principale ».')
        return E, A
    try: pr = json.loads((bake / 'forme.json').read_text(encoding='utf-8'))['principale']
    except (OSError, ValueError, KeyError): return ['Calcul de la tête incomplet (forme.json illisible) : recréer la tête.'], []
    besoin = {'sharp': [bake / pr / 'cam_tete.npz'], 'sapiens': [bake / pr / 'cam_tete.npz', bake / pr / 'sapiens_raw_0.npz', R / 'textures/albedo.png']}
    besoin['hybride'] = besoin['sapiens1'] = besoin['sapiens']
    E += [f'Fichier de la tête manquant : {p.relative_to(R).as_posix()} (recréer la tête)' for p in besoin.get(m, []) if not p.is_file()]
    if m in ('sapiens', 'sapiens1', 'hybride') and not (Path(_ch.RAC) / 'Face3D/RealDenseFace/weights/flame/flame_assets.npz').is_file():
        E.append('Dépendance absente : Face3D/RealDenseFace/weights/flame/flame_assets.npz (repère FLAME des splats Sapiens).')
    if m == 'sapiens' and not all((bake / x / 'sapiens_raw_0.npz').is_file() for x in json.loads((bake / 'forme.json').read_text(encoding='utf-8')).get('vues', [])): A.append('Une photo sans relief Sapiens2 sera ignorée.')
    if m == 'hybride' and v['couleur'] and len(json.loads((bake / 'forme.json').read_text(encoding='utf-8')).get('vues', [])) < 2: A.append('Une seule photo : la couleur ne sera pas réoptimisée.')
    return E, A


def machine(sorties=None, lecture=None):
    """avertissements sur le poste : carte, memoire GPU libre, disque"""
    A = []; G = (lecture or diagnostic.smi)('memory.free')
    if not G: A.append('Aucune carte NVIDIA vue (nvidia-smi absent) : les calculs GPU échoueront.')
    elif max(int(float(l[0])) for l in G) < GPU_MIN_MO: A.append(f'Mémoire GPU libre faible ({max(int(float(l[0])) for l in G)} Mo) : « Libérer la mémoire » avant de lancer.')
    base = Path(sorties or _ch.SORTIE)
    while not base.exists() and base != base.parent: base = base.parent
    libre = shutil.disk_usage(base).free / 1e9
    if libre < DISQUE_MIN_GO: A.append(f'Peu de place sur le disque des sorties : {libre:.1f} Go.')
    return A


def reserve(lecture=None):
    """une tete ouvre des fichiers de poids de 20 Go, que Windows reserve en entier : sinon erreur 1455 en plein calcul"""
    libre = (lecture or memoire.ram)(True)[1]
    return [f'Mémoire Windows presque pleine ({libre / 1024:.0f} Go libres, {RESERVE_MIN_MO // 1024} conseillés) : ferme les gros logiciels (Unreal, autre calcul) si la création échoue.'] if libre is not None and libre < RESERVE_MIN_MO else []


def verifie(R, m, o=None, lecture=None):
    if m not in moteurs.MOTEURS: return {'erreurs': [f'Moteur inconnu : {m}'], 'avertissements': []}
    try:
        v, E = valeurs_une_a_une(m, o); A = []
        if moteurs.MOTEURS[m]['externe']:
            manque = moteurs.manque(m); E += [f'Dépendance absente : {x}' for x in manque]
        e, a = entrees(R, m, v); E += e; A += a
        e, a = combinaisons(m, v); E += e; A += a
        E += chemins_saisis(m, v)
        if moteurs.MOTEURS[m]['externe'] and not manque:
            E += [f'Poids absents : {x["fichier"]}' for x in moteurs.poids(m, v) if not x['present']]
            try:
                for _, argv, dossier, _env in moteurs.commandes(m, v, Path(R) / 'entrees', Path(R) / 'sortie', Path(R)): E += [f'Dépendance absente : {x}' for x in diagnostic.sorte(argv, dossier)]
            except ValueError as x: E.append(str(x))
        A += machine(lecture=lecture)
    except Exception as x:                       # la verification elle-meme ne doit pas bloquer sans explication
        return {'erreurs': [f'Vérification impossible : {type(x).__name__} : {x}'], 'avertissements': []}
    return {'erreurs': list(dict.fromkeys(E)), 'avertissements': list(dict.fromkeys(A))}

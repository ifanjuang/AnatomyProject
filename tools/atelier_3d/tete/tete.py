"""Une tete 3D a partir d'une ou plusieurs photos. Tout en local.

  tete <nom> <photo ou dossier> [autres photos...] [options]

options :
  --forme p3d|flame          forme du visage : Pixel3DMM au repos + relief Face Anything (p3d, par defaut) ou l'ancienne FLAME (flame)
  --nez / --sans-nez         (p3d) caler le nez sur toutes les photos : aide certaines personnes, nuit a d'autres
  --peau / --sans-peau       (p3d) peau detaillee : vrais plis (normales Pixel3DMM) en normal map, albedo = photos sans
                             leur eclairage, reflets vus sur les photos, carte SSS (oreilles, levres, nez)
  --visionneuse / --sans-visionneuse
                             visionneuse 3D WebGL locale (diffusion sous la peau, ombres) dans <sortie>/visionneuse
  --mediane / --sans-mediane (p3d) relief = mediane des deplacements Face Anything de chaque photo (au plus 4), au lieu
                             de la photo principale seule ; aide le sujet 1 au juge de profil, a essayer par personne
  --principale <fichier>     photo principale (forme et relief) ; sinon la plus de face, yeux ouverts, bouche fermee
  --sans-meches              ne pas retirer de la texture ce qui est pres des cheveux (marge : --set meches=0.05)
  --freeuv / --sans-freeuv   remplir ou non avec FreeUV les zones qu'aucune photo ne voit
  --cheveux / --sans-cheveux ajouter ou non les cheveux (coque 3D depuis la photo principale)
  --sapiens / --sans-sapiens caler le volume du visage sur la profondeur Sapiens2 (dosage : --set sapiens=0.5)
  --faceanything / --sans-faceanything
                             deformer le visage sur la surface Face Anything (dosage : --set faceanything=0.5)
  --corps / --sans-corps     ajouter le corps (SAM-3D-Body) raccorde a la tete, sous-couche unie, sans habits
  --photo-corps <fichier>    photo ou l'on voit le corps (repeter l'option) ; sinon les photos de la tete
  --reference <fichier>      photo qui fixe la couleur de peau (sinon choix automatique)
  --sans-video               images fixes seulement
  --config <fichier.json>    reglages (par defaut : tete/config.json)
  --set cle=valeur           changer un reglage sans fichier, ex. --set pores=0.4
  --refaire                  ignorer ce qui est deja calcule
"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; moteur = _ch.moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path
for f_ in (sys.stdout, sys.stderr): f_.reconfigure(encoding='utf-8', errors='replace')      # sinon un accent dans une erreur fait planter l'affichage de l'erreur
F = Path((RAC + '/Face3D')); S = Path(_ch.CODE) / 'scripts'; T = Path(_ch.CODE) / 'tete'
W = _ch.WORKER
IV = (moteur('Intrinsic') + '/venv/Scripts/python.exe')
GNM_PY = (moteur('GNM') + '/venv/Scripts/python.exe')
SHARP_PY = _ch.WORKER
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('nom'); ap.add_argument('photos', nargs='+', type=Path)
g = ap.add_mutually_exclusive_group(); g.add_argument('--freeuv', dest='freeuv', action='store_true', default=None); g.add_argument('--sans-freeuv', dest='freeuv', action='store_false')
g2 = ap.add_mutually_exclusive_group(); g2.add_argument('--cheveux', dest='cheveux', action='store_true', default=None); g2.add_argument('--sans-cheveux', dest='cheveux', action='store_false')
g3 = ap.add_mutually_exclusive_group(); g3.add_argument('--sapiens', dest='sapiens', action='store_const', const=1, default=None); g3.add_argument('--sans-sapiens', dest='sapiens', action='store_const', const=0)
g5 = ap.add_mutually_exclusive_group(); g5.add_argument('--faceanything', dest='faceanything', action='store_const', const=1, default=None); g5.add_argument('--sans-faceanything', dest='faceanything', action='store_const', const=0)
g4 = ap.add_mutually_exclusive_group(); g4.add_argument('--corps', dest='corps', action='store_true', default=None); g4.add_argument('--sans-corps', dest='corps', action='store_false')
ap.add_argument('--forme', choices=('gnm', 'p3d', 'flame'), help='forme de base : gnm (Google, converti en FLAME), p3d (Pixel3DMM), flame (RealDenseFace)'); g6 = ap.add_mutually_exclusive_group(); g6.add_argument('--nez', dest='nez', action='store_true', default=None); g6.add_argument('--sans-nez', dest='nez', action='store_false')
g8 = ap.add_mutually_exclusive_group(); g8.add_argument('--peau', dest='peau', action='store_true', default=None); g8.add_argument('--sans-peau', dest='peau', action='store_false')
g9 = ap.add_mutually_exclusive_group(); g9.add_argument('--visionneuse', dest='visionneuse', action='store_true', default=None); g9.add_argument('--sans-visionneuse', dest='visionneuse', action='store_false')
g7 = ap.add_mutually_exclusive_group(); g7.add_argument('--mediane', dest='mediane', action='store_true', default=None); g7.add_argument('--sans-mediane', dest='mediane', action='store_false')
ap.add_argument('--photo-corps', action='append', default=[], type=Path, metavar='PHOTO', help='photo pour deviner le corps (a repeter) ; active --corps'); ap.add_argument('--principale'); ap.add_argument('--sans-meches', action='store_true')
ap.add_argument('--focale', action='append', default=[], metavar='PHOTO=VALEUR', help="focale d'une photo : auto (estimee), exif, ou mm plein format (90mm ; 45mm*2 pour un capteur x2) ; PHOTO=* pour toutes. ex. --focale photo1.jpg=16200 --focale *=exif")
ap.add_argument('--splats-sapiens', action='store_true', help='splats Sapiens2 de la tete, cales sur FLAME (splats/tete_sapiens.ply)')
ap.add_argument('--combler', action='store_true', help='points sur la tete FLAME la ou la photo ne voit rien, colores par la texture (splats/comble_flame.ply)')
ap.add_argument('--export', metavar='FORMATS', help='formats separes par des virgules : obj,ply,glb,usda,splats_ply,splat (dossier export/)')
ap.add_argument('--couleur', metavar='JSON', help='reglages de couleur de la texture, ex. \'{"temperature": 5500, "dominante": 0.3}\' (voir couleur_maps.py)')
ap.add_argument('--sharp', action='store_true', help='splats SHARP de la tete, cales sur FLAME (splats/tete_sharp.ply)')
ap.add_argument('--couleur-photos', choices=['non', 'peau', 'hvd', 'hvd+peau'], help='correction auto de la couleur des photos avant la texture : peau = memes teinte et luminosite de peau sur toutes les photos ; hvd = balance des blancs HVDualformer ; hvd+peau = les deux')
ap.add_argument('--sapiens-pas', type=int, help='densite des splats Sapiens2 : 1 = un splat par pixel de la photo, 2 (defaut), 3 ; 0 = auto (400 000 max)')
ap.add_argument('--peau-splats', choices=['maillage', 'sapiens'], help="peau des splats hybrides : surfels poses sur le maillage recale (defaut, propres de tous les cotes) ou splats Sapiens2 tires des pixels")
ap.add_argument('--gnm', action='store_true', help='ajouter la tete GNM (Google) ajustee sur toutes les photos, focales du pipeline, texture cuite')
ap.add_argument('--yeux-gnm', dest='yeux_gnm', action='store_true', default=None, help='yeux GNM meme avec Pixel3DMM (par defaut : chaque moteur garde les siens)'); ap.add_argument('--iris-dessine', dest='yeux_gnm', action='store_false', help='ancien iris dessine')
for n_, h_ in (('cils', 'cils en bandes texturees'), ('sourcils', 'sourcils en bandes texturees'), ('humide', 'bord interne des paupieres et film de larme'), ('cornee', 'cornee a reflet, yeux GNM nettoyes du reflet de la photo'), ('levres', 'levres : roughness et speculaire realistes'), ('paupieres', 'contour des yeux cale sur les photos'), ('groom', 'cheveux en meches (SAFE-Hair) et Groom Unreal')): ap.add_argument(f'--sans-{n_}', dest=f'sans_{n_}', action='store_true', help=f'desactiver : {h_}')
ap.add_argument('--yeux-maillage', action='store_true', help='yeux = globes FLAME colores par la photo (au lieu des splats Sapiens2)')
ap.add_argument('--coque-cheveux', type=float, metavar='MM', help='coque de cheveux sur le crane FLAME, a MM mm (0 = sans ; 8 conseille)')
ap.add_argument('--sans-optim-couleur', action='store_true', help='ne pas optimiser la couleur des splats hybrides sur toutes les photos (gsplat)')
ap.add_argument('--sans-hybride', action='store_true', help='ne pas assembler tete_hybride (peau Sapiens2 + cheveux + non vu FLAME)')
ap.add_argument('--sapiens-ronds', action='store_true', help='splats Sapiens2 ronds (ancien) au lieu de plats orientes selon la surface')
ap.add_argument('--sharp-multi', action='store_true', help='SHARP sur toutes les photos : la principale garde tout, les autres comblent (splats/tete_sharp_multi.ply)')
ap.add_argument('--sr-photos', action='store_true', help='agrandit les photos (x4) avant la texture HD : detail infere')
ap.add_argument('--kandinsky', type=float, metavar='DOSAGE', help='finition Kandinsky de la texture, 0 a 1 : detail genere')
ap.add_argument('--texture', choices=('1024', '2048', '4096', '8192', '16384', 'auto'), help='taille de la texture couleur ; auto = la plus fine que les photos justifient')
ap.add_argument('--reference'); ap.add_argument('--sans-video', action='store_true'); ap.add_argument('--config', type=Path); ap.add_argument('--set', action='append', default=[]); ap.add_argument('--refaire', action='store_true')
a = ap.parse_args()
C = json.load(open(T / 'config.json', encoding='utf-8'))
if a.config: C.update(json.load(open(a.config, encoding='utf-8')))
for kv in a.set:
    k, v = kv.split('=', 1)
    if k not in C: sys.exit(f'reglage inconnu : {k} (possibles : {", ".join(C)})')
    try: C[k] = json.loads(v)
    except ValueError: C[k] = v
if a.forme: C['forme'] = a.forme
if a.nez is not None: C['nez'] = a.nez
if a.mediane is not None: C['mediane'] = a.mediane
if a.peau is not None: C['peau'] = a.peau
if a.visionneuse is not None: C['visionneuse'] = a.visionneuse
if a.principale: C['principale'] = a.principale
if a.sr_photos: C['sr_photos'] = True
if a.sharp: C['sharp'] = True
if a.sharp_multi: C['sharp'] = C['sharp_multi'] = True
if a.sapiens_ronds: C['sapiens_orientes'] = False
if a.sapiens_pas is not None: C['sapiens_pas'] = a.sapiens_pas
if a.sans_hybride: C['hybride'] = False
if a.sans_optim_couleur: C['optim_couleur'] = False
if a.yeux_maillage: C['yeux_maillage'] = True
if a.gnm: C['gnm'] = True
for n_ in ('cils', 'sourcils', 'humide', 'cornee', 'levres', 'paupieres', 'groom'):
    if getattr(a, f'sans_{n_}'): C[n_] = False
if a.yeux_gnm is not None: C['yeux_gnm'] = a.yeux_gnm
if a.coque_cheveux is not None: C['coque_cheveux_mm'] = a.coque_cheveux
if a.peau_splats: C['peau_splats'] = a.peau_splats
if a.couleur_photos: C['couleur_photos'] = a.couleur_photos
if a.couleur: C['couleur'] = json.loads(a.couleur)
if a.export: C['export'] = [x.strip() for x in a.export.split(',') if x.strip()]
if a.splats_sapiens: C['splats_sapiens'] = True
if a.combler: C['combler'] = True
for kv in a.focale:
    k_, v_ = kv.rsplit('=', 1); C.setdefault('focales', {})[k_] = v_
if a.kandinsky is not None: C['kandinsky'] = a.kandinsky
if a.texture: C['texture'] = a.texture if a.texture == 'auto' else int(a.texture)
if a.sans_meches: C['meches'] = 0
SPLATS_SEULS = C['forme'] == 'aucune'                             # camera, forme rapide et Sapiens2 seulement, puis les moteurs de splats
def autres_mesh():                                                  # sorties de forme demandees en plus, rangees dans splats/externe/<moteur>/sortie
    import moteurs
    for m_ in splats_choix.mesh_demandes(C): say(f'{moteurs.MOTEURS[m_]["nom"]} (sortie en plus)'); rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', *splats_choix.commande_creation(R, m_, C)], check=False); say(('  impossible, je continue sans : ' if rc else '  ') + (o_.strip().splitlines() or ['?'])[-1][:300])
if SPLATS_SEULS: C.update(forme='gnm', relief=0, **{k: False for k in ('peau', 'mediane', 'paupieres', 'nez', 'nez_forme', 'nez_dos', 'visage_contour', 'menton', 'levres_forme', 'corps', 'groom')})
P3D = C['forme'] in ('p3d', 'gnm'); FORME_GNM = C['forme'] == 'gnm'   # meme suite pour les deux : tete au repos + expressions en FLAME
if P3D and (a.sapiens or a.faceanything): sys.exit('avec --forme gnm ou p3d le relief Face Anything est deja applique (dosage : --set relief=0.5) ; --sapiens et --faceanything vont avec --forme flame')
if C['nez'] and not P3D: sys.exit('--nez va avec --forme gnm ou p3d')
if C.get('mediane') and not P3D: sys.exit('--mediane va avec --forme gnm ou p3d')
if P3D: C['sapiens'] = C['faceanything'] = 0
if a.freeuv is not None: C['freeuv'] = a.freeuv
if a.cheveux is not None: C['cheveux'] = a.cheveux
if a.sapiens is not None: C['sapiens'] = a.sapiens
if a.faceanything is not None:
    C['faceanything'] = a.faceanything
    if a.faceanything and a.sapiens is None: C['sapiens'] = 0
if a.sapiens and a.faceanything is None: C['faceanything'] = 0
if C['sapiens'] and C['faceanything']: sys.exit('choisir --sapiens ou --faceanything, pas les deux')
if a.photo_corps and a.corps is None: C['corps'] = True
if a.corps is not None: C['corps'] = a.corps
for p_ in a.photo_corps:
    if not p_.is_file(): sys.exit(f'photo du corps introuvable : {p_}')
if a.photo_corps: C['photos_corps'] = [p_.resolve().as_posix() for p_ in a.photo_corps]
if a.reference: C['reference'] = a.reference
if C['mouvement'] not in ('tete', 'lumiere'): sys.exit('mouvement : tete ou lumiere')
if a.sans_video: C['video'] = False
who = a.nom
if not who.replace('_', '').replace('-', '').isalnum(): sys.exit('nom : lettres, chiffres, - et _ seulement')
photos = []
for p in a.photos:
    p = p.resolve()
    if p.is_dir(): photos += sorted(x for x in p.iterdir() if x.suffix.lower() in ('.jpg', '.jpeg', '.png'))
    elif p.is_file(): photos.append(p)
    else: sys.exit(f'introuvable : {p}')
if not photos: sys.exit('aucune photo (.jpg, .jpeg, .png)')
R = Path(C['sortie'] or _ch.SORTIE) / who; O = R / 'travail'
if a.refaire and O.exists(): shutil.rmtree(O)
tmp = O / '_tmp'; tmp.mkdir(parents=True, exist_ok=True)
RAW = O / f'9F-bake-uv-{who}-multi-20261216'; INT = O / '9F-intrinsic-20261216'; MAPS = O / f'9F-maps-20261216/{who}'
import hashlib
views = {}
for p in photos:
    st = p.stat(); views['p' + hashlib.sha1(f'{p}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()[:8]] = p
env = dict(os.environ, TEMP=(RAC + '\\tmp'), TMP=(RAC + '\\tmp'), HF_HUB_OFFLINE='1', TETE_OUT=O.as_posix() + '/')
for k in ('REF', 'ALB', 'COV', 'YAW', 'CHEVEUX', 'CORPS', 'SINGLE', 'TETE_PEOPLE', 'TETE_IRIS'): env.pop(k, None)
env.update(TETE_GRAIN='1' if C['grain'] else '0', TETE_PORES=str(float(C['pores'])), TETE_ZONES=json.dumps(C['brillance']), TETE_TAILLE=str(C['taille']), TETE_DIST=str(C['distance']))
log = open(O / 'journal.txt', 'a', encoding='utf-8'); t0 = time.time()
def say(m): print(f'[{int(time.time() - t0):4d} s] {m}', flush=True)
def run(cmd, check=True, **extra):
    log.write('\n$ ' + ' '.join(map(str, cmd)) + '\n'); log.flush()
    r = subprocess.run(list(map(str, cmd)), env={**env, **extra}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    log.write(r.stdout); log.flush()
    if r.returncode and check: print(r.stdout[-2500:]); sys.exit(f'\nechec. details : {O / "journal.txt"}')
    return r.returncode, r.stdout
for n in views: (RAW / n).mkdir(parents=True, exist_ok=True)
def stage(label, done, cmd_for):
    todo = {n: {'photo': views[n].as_posix(), 'dossier': (RAW / n).as_posix()} for n in views if not (RAW / n / done(n)).exists()}
    if todo:
        say(f'{label} ({len(todo)} photo{"s" * (len(todo) > 1)})')
        jf = tmp / f'{label.split()[0]}.json'; jf.write_text(json.dumps(todo), encoding='utf-8'); run(cmd_for(jf))
    for n in [n for n in views if not (RAW / n / done(n)).exists()]:
        say(f'  ecartee ({label} impossible) : {views[n].name}'); del views[n]
    if not views: sys.exit('aucune photo exploitable')
def rdf_cmd(jf):
    b = tmp / 'rdf.bat'
    b.write_text(f'@echo off\ncall "{_ch.VCVARS}" -vcvars_ver=14.44\nset "CUDA_HOME={_ch.CUDA}"\nset "CUDA_PATH=%CUDA_HOME%"\nset "PATH=%CUDA_HOME%\\bin;%PATH%"\nset TORCH_CUDA_ARCH_LIST=8.9\nset TORCH_EXTENSIONS_DIR={RAC}\\Face3D\\torch_ext\nset TORCH_HOME={RAC}\\Face3D\\torch_home\nset TORCHDYNAMO_DISABLE=1\n"{RAC}\\Face3D\\venv-rdf\\Scripts\\python.exe" "{_ch.CODE}/tete\\rdf.py" "%~1"\n', encoding='ascii')
    return ['cmd', '/c', b, jf]
def focale_voulue(n):
    """focale demandee pour la photo n : None (estimee par RealDenseFace) ou pixels (imposee, saisie ou EXIF)"""
    fo = {k.lower(): v for k, v in (C.get('focales') or {}).items()}
    v = str(fo.get(views[n].name.lower(), fo.get('*', 'auto'))).strip().lower()
    if v in ('', 'auto', 'none'): return None, 'estimee'
    if v == 'exif':
        sys.path.insert(0, str(T)); from focale_exif import focale as f_exif
        q, msg = f_exif(views[n])
        if not q: sys.exit(f'EXIF inutilisable pour {views[n].name} : {msg}')
        return q['f_px'], q['source']
    sys.path.insert(0, str(T)); from focale_exif import en_pixels, taille_orientee
    try:
        return en_pixels(v, taille_orientee(views[n])), f'saisie {v}'
    except ValueError as e: sys.exit(str(e))
FOC = {}
for n in list(views):
    f_, src = focale_voulue(n); FOC[n] = (f_, src); (RAW / n).mkdir(parents=True, exist_ok=True)
    mq = RAW / n / 'focale.txt'; voulu = 'auto' if f_ is None else f'{f_}'
    if mq.exists() and mq.read_text() != voulu or not mq.exists() and voulu != 'auto' and (RAW / n / 'cam.npz').exists():
        say(f'  focale changee pour {views[n].name} : {voulu} -> camera, forme et relief recalcules')
        for x in (RAW / n / 'cam.npz', MAPS / 'faceanything.txt', MAPS / f'fa_{n}.npz'): x.unlink(missing_ok=True)
    mq.write_text(voulu)
_stage0 = stage
def stage(label, done, cmd_for):
    if label.startswith('FLAME'):
        todo = {n: {'photo': views[n].as_posix(), 'dossier': (RAW / n).as_posix(), **({'focale': FOC[n][0]} if FOC[n][0] else {})} for n in views if not (RAW / n / done(n)).exists()}
        if todo:
            say(f'{label} ({len(todo)} photo{"s" * (len(todo) > 1)})')
            jf = tmp / 'FLAME.json'; jf.write_text(json.dumps(todo), encoding='utf-8'); run(cmd_for(jf))
        for n in [n for n in views if not (RAW / n / done(n)).exists()]:
            say(f'  ecartee ({label} impossible) : {views[n].name}'); del views[n]
        import numpy as np
        for n in views: say(f"  focale {views[n].name} : {float(np.load(RAW / n / 'cam.npz')['K'][0, 0]):.0f} px ({FOC[n][1]})")
    else: _stage0(label, done, cmd_for)
stage('FLAME (forme et camera)', lambda n: 'cam.npz', rdf_cmd)
stage('MediaPipe (reperes)', lambda n: 'mp.json', lambda jf: [F / 'venv-mp/Scripts/python.exe', '-I', T / 'mp_vue.py', jf])
sys.path.insert(0, str(T)); from sapiens2_modeles import SIGNATURE as SAPIENS2
for n in views:                                                   # calcul fait avec un autre modele Sapiens2 : on refait, et les projections qui en dependent
    ms = RAW / n / 'sapiens2.txt'
    if (RAW / n / f'seg_{n}.npz').exists() and (not ms.exists() or ms.read_text() != SAPIENS2):
        for p_ in (RAW / n / f'seg_{n}.npz', RAW / n / 'v5_bake_H_auto.npz', INT / f'{who}-bake' / n / 'v5_bake_H_auto.npz', RAW / n / 'meches.txt'): p_.unlink(missing_ok=True)
stage('Sapiens2 (peau, profondeur)', lambda n: f'seg_{n}.npz', lambda jf: [W, '-I', T / 'sapiens.py', jf])
for n in views: (RAW / n / 'sapiens2.txt').write_text(SAPIENS2)
MAPS.mkdir(parents=True, exist_ok=True)
def note_photo(n):
    """photo principale : la plus de face, assez grande, yeux ouverts, bouche fermee (reperes MediaPipe)"""
    import numpy as np
    L = np.array(json.load(open(RAW / n / 'mp.json'))[n]['L']); iod = np.linalg.norm(L[33] - L[263]); dl, dr = np.linalg.norm(L[4] - L[33]), np.linalg.norm(L[4] - L[263])
    yeux = (np.linalg.norm(L[159] - L[145]) + np.linalg.norm(L[386] - L[374])) / (2 * iod)
    return min(iod, 250) / 250 * (1 - abs(dl - dr) / (dl + dr)) ** 4 * np.exp(-6 * np.linalg.norm(L[13] - L[14]) / iod) * min(yeux / .08, 1)
def ajuste_gnm(ordre):                                            # GNM sur toutes les photos : sert a la forme, aux yeux et a la tete GNM d'origine
    import numpy as np
    gd = MAPS / 'gnm'; gd.mkdir(parents=True, exist_ok=True); mg = gd / 'job.json'
    jg = {'photos': [views[n].as_posix() for n in ordre], 'focales_px': [float(np.load(RAW / n / 'cam.npz')['K'][0, 0]) for n in ordre], 'vues': ordre, 'sortie': (gd / 'gnm.npz').as_posix()}
    if not (gd / 'gnm.npz').exists() or not mg.exists() or json.loads(mg.read_text(encoding='utf-8')) != jg:
        say(f'GNM (Google) : ajustement sur {len(ordre)} photo(s), focales du pipeline'); mg.write_text(json.dumps(jg), encoding='utf-8'); (gd / 'gnm.npz').unlink(missing_ok=True)
        rc, o_ = run([GNM_PY, '-X', 'utf8', T / 'gnm_fit.py', mg], check=False, TF_CPP_MIN_LOG_LEVEL='2', GNM_CACHE_DIR=(RAC + '/models/gnm'))
        if rc: mg.unlink(missing_ok=True); (gd / 'gnm.npz').unlink(missing_ok=True); say('  GNM impossible : ' + (o_.strip().splitlines() or ['?'])[-1])
    return gd
forme_principale = None
if P3D:
    if C['principale']:
        pr = [n for n, p in views.items() if Path(C['principale']).name.lower() == p.name.lower()]
        if not pr: sys.exit(f'--principale : {C["principale"]} ne fait pas partie des photos utilisees')
        forme_principale = pr[0]
    notes = {n: note_photo(n) for n in views}; forme_principale = forme_principale or max(notes, key=notes.get)
    ordre_f = [forme_principale] + sorted((n for n in views if n != forme_principale), key=lambda n: -notes[n])
    say(f'photo principale : {views[forme_principale].name}')
    fz, marque = MAPS / 'faceanything.npz', MAPS / 'faceanything.txt'; ns = ordre_f[:2]
    if C['relief'] and (not fz.exists() or not marque.exists() or marque.read_text() != ' '.join(ns)):
        say('Face Anything (relief du visage)')
        rc, _ = run([(moteur('FaceAnything') + '/venv/Scripts/python.exe'), '-I', '-X', 'utf8', T / 'faceanything.py', fz, *(f'{views[n].as_posix()}|{(RAW / n / "cam.npz").as_posix()}' for n in ns)], check=False)
        if rc: fz.unlink(missing_ok=True); say('  Face Anything impossible, forme sans relief (details : travail/journal.txt)')
        else: marque.write_text(' '.join(ns))
    if FORME_GNM:
        import numpy as np
        gd, gz = ajuste_gnm(ordre_f), MAPS / 'gnm_flame.npz'
        rc = 1
        if (gd / 'gnm.npz').exists():
            rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'gnm_flame.py', gd / 'gnm.npz', gz], check=False)
            if rc: say('  conversion GNM -> FLAME impossible : ' + (o_.strip().splitlines() or ['?'])[-1])
        if rc: FORME_GNM = False; say('  je continue avec Pixel3DMM')
    pz, marque = MAPS / 'pixel3dmm.npz', MAPS / 'pixel3dmm.txt'
    sig_p3d = ' '.join(ordre_f) + ('' if int(C.get('p3d_taille', 256)) == 256 else f" taille={int(C['p3d_taille'])}")
    if FORME_GNM:
        pz = gz
        if C.get('peau') and any(not (F / 'p3d_work/preprocessed' / f'm_{n}' / 'p3dmm/normals/00000.png').exists() for n in ordre_f):
            say('normales de la peau (reseau Pixel3DMM, sans le suivi)')
            jf = tmp / 'pixel3dmm.json'; jf.write_text(json.dumps({'tag': f'{who}_tete', 'vues': [[n, views[n].as_posix()] for n in ordre_f], 'pretraitement_seul': True}), encoding='utf-8')
            run([F / 'venv-p3d/Scripts/python.exe', '-X', 'utf8', T / 'pixel3dmm.py', jf, MAPS / 'pixel3dmm.npz'], check=False)
    elif not pz.exists() or not marque.exists() or marque.read_text() != sig_p3d:
        say('Pixel3DMM (forme au repos et expressions)')
        jf = tmp / 'pixel3dmm.json'; jf.write_text(json.dumps({'tag': f'{who}_tete', 'vues': [[n, views[n].as_posix()] for n in ordre_f], 'size': int(C.get('p3d_taille', 256))}), encoding='utf-8')
        run([F / 'venv-p3d/Scripts/python.exe', '-X', 'utf8', T / 'pixel3dmm.py', jf, pz]); marque.write_text(sig_p3d)
    say('forme du visage')
    src_relief, opt_f = (fz if fz.exists() and C['relief'] else '-'), {'relief': C['relief'], 'nez': int(bool(C['nez'])), 'moteur': 'GNM' if FORME_GNM else 'Pixel3DMM'}
    if C.get('mediane') and src_relief != '-' and len(ordre_f) > 2:
        autres = ordre_f[1:4]; tr = [[(MAPS / f'fa_{n}.npz').as_posix(), f'{views[n].as_posix()}|{(RAW / n / "cam.npz").as_posix()}'] for n in autres if not (MAPS / f'fa_{n}.npz').exists()]
        if tr:
            say(f'Face Anything sur {len(tr)} autre(s) photo(s) (mediane)'); jt = tmp / 'fa_travaux.json'; jt.write_text(json.dumps(tr), encoding='utf-8')
            run([(moteur('FaceAnything') + '/venv/Scripts/python.exe'), '-I', '-X', 'utf8', T / 'faceanything.py', jt], check=False)
        rl = [[ordre_f[0], fz.as_posix()]] + [[n, (MAPS / f'fa_{n}.npz').as_posix()] for n in autres if (MAPS / f'fa_{n}.npz').exists()]
        if len(rl) > 2: src_relief = tmp / 'reliefs.json'; src_relief.write_text(json.dumps(rl), encoding='utf-8'); opt_f['mode'] = 'vecteurs'; say(f'  relief : mediane de {len(rl)} photos')
        else: say('  mediane impossible (moins de 3 reliefs), relief de la photo principale')
    o_ = run([W, '-I', T / 'forme_p3d.py', RAW, pz, src_relief, json.dumps(opt_f)])[1]
    say('  ' + o_.strip().splitlines()[-1])
    for p_ in RAW.glob('*/cam_tete*_avant_paupieres.npz'): p_.unlink()   # copies de la forme precedente
    if C.get('paupieres', True):
        rc, o_ = run([W, '-I', '-X', 'utf8', T / 'paupieres.py', RAW], check=False); say('contour des yeux cale sur les photos : ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  paupieres : echec, forme gardee telle quelle')
    for p_ in RAW.glob('*/cam_tete*_avant_nez.npz'): p_.unlink()
    if C.get('nez_forme', True):
        rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'nez_forme.py', RAW], check=False); say('nez cale sur les photos : ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  nez : echec, forme gardee telle quelle')
    for p_ in RAW.glob('*/cam_tete*_avant_dos.npz'): p_.unlink()
    if not (R / 'reglages.json').exists(): (R / 'reglages.json').write_text(json.dumps({'photos': [views[n].name for n in views], 'vues': {n: views[n].as_posix() for n in views}}), encoding='utf-8')      # les etapes suivantes y lisent le chemin des photos ; reecrit a la fin
    if C.get('nez_dos', True):
        rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'nez_dos.py', RAW, R], check=False); say('dos du nez lu sur les profils : ' + (o_.strip().splitlines() or ['?'])[-1][:300] if not rc else '  dos du nez : echec, forme gardee telle quelle')
    for p_ in [*RAW.glob('*/cam_tete*_avant_contour.npz'), *RAW.glob('*/cam_tete*_avant_levres.npz')]: p_.unlink()
    if C.get('visage_contour', True):
        rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'visage_contour.py', RAW, R], check=False); say('front, joues et menton cales sur les contours : ' + (o_.strip().splitlines() or ['?'])[-1][:400] if not rc else '  contour du visage : echec, forme gardee telle quelle')
    if C.get('menton', True):
        rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'menton.py', RAW, R], check=False); say('hauteur du menton (juge face-alignment) : ' + (o_.strip().splitlines() or ['?'])[-1][:300] if not rc else '  menton : echec, forme gardee telle quelle')
    if C.get('levres_forme', True):
        rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'levres_forme.py', RAW], check=False); say('levres calees sur les photos : ' + (o_.strip().splitlines() or ['?'])[-1][:400] if not rc else '  levres : echec, forme gardee telle quelle')
    for n in [n for n in views if not (RAW / n / 'cam_tete.npz').exists() or n not in json.load(open(RAW / 'forme.json'))['vues']]:
        say(f'  ecartee (suivi du visage impossible) : {views[n].name}'); del views[n]
if SPLATS_SEULS:
    if not views: sys.exit('aucune photo exploitable')
    sys.path.insert(0, str(T)); import splats_choix, moteurs
    fr = R / 'reglages.json'; V_ = {n: views[n].as_posix() for n in views}; CV = json.load(open(a.config, encoding='utf-8')) if a.config else {}
    if (R / 'textures' / 'albedo.png').exists(): sys.exit('cette personne a deja un maillage : changer seulement ses splats')
    try: garde = json.loads(fr.read_text(encoding='utf-8'))
    except (OSError, ValueError): garde = {}
    if set(garde.get('vues') or {}) != set(V_): splats_choix.effacer(R); [(R / 'splats' / f'{f}.ply').unlink(missing_ok=True) for M_ in splats_choix.METHODES.values() for f in M_[1]]      # autres photos : les anciens nuages n'iraient plus
    fr.write_text(json.dumps({**C, **CV, 'forme': 'aucune', 'photos': [views[n].name for n in views], 'vues': V_, 'principale': forme_principale, 'focales_px': {views[n].name: float(np.load(RAW / n / 'cam.npz')['K'][0, 0]) for n in views}}, indent=2, ensure_ascii=False), encoding='utf-8')
    bons = 0
    for m_ in splats_choix.demandes({**C, **CV}):
        say(f'tete en splats ({m_}), sans maillage'); rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', *splats_choix.commande_creation(R, m_, C)], check=False); bons += not rc
        say(('  splats impossibles : ' if rc else '  ') + (o_.strip().splitlines() or ['?'])[-1][:300])
    if not bons:                                                      # pas de tete vide dans la liste
        fr.write_text(json.dumps(garde, indent=2, ensure_ascii=False), encoding='utf-8') if garde else fr.unlink(missing_ok=True); sys.exit(f'aucun moteur de splats n a abouti. details : {O / "journal.txt"}')
    autres_mesh(); say(f'fini : {R}'); sys.exit(0)
camf = lambda n: RAW / n / ('cam_tete.npz' if P3D else 'cam.npz')
def empreinte(n):
    import numpy as np
    return hashlib.sha1(np.load(camf(n))['Xc'].tobytes()).hexdigest()
views_orig = dict(views)
mode_c = str(C.get('couleur_photos') or 'non')                   # correction auto de la couleur des photos (peau, hvd, hvd+peau)
def oublie_texture(n):                                           # tout ce qui depend des couleurs de la photo n
    for p_ in (RAW / n / 'v5_bake_H_auto.npz', INT / f'{who}-bake' / n / 'v5_bake_H_auto.npz', RAW / n / 'meches.txt', INT / who / f'{n}.png', INT / 'spec' / who / f'{n}.png'):
        p_.unlink(missing_ok=True)
if mode_c != 'non':
    sig = mode_c + '|' + ','.join(sorted(views)); pc = {n: RAW / n / 'photo_couleur.png' for n in views}
    mq = lambda n: RAW / n / 'couleur_photo.txt'
    if any(not pc[n].exists() or not mq(n).exists() or mq(n).read_text() != sig for n in views):
        say(f'couleur des photos ({mode_c})'); hv = {}
        if 'hvd' in mode_c:
            ji, jo = tmp / 'hvd_in.json', tmp / 'hvd_out.json'; ji.write_text(json.dumps([views[n].as_posix() for n in views]), encoding='utf-8')
            run([F / 'venv-p3d/Scripts/python.exe', '-X', 'utf8', T / 'hvdualformer_wb.py', ji, jo]); hv = json.loads(jo.read_text(encoding='utf-8'))
        jc = tmp / 'photo_couleur.json'
        jc.write_text(json.dumps(dict(mode=mode_c, hvd=hv, rapport=(RAW / 'couleur_photos.json').as_posix(),
                                      vues=[dict(n=n, photo=views[n].as_posix(), seg=(RAW / n / f'seg_{n}.npz').as_posix(), sortie=pc[n].as_posix()) for n in views])), encoding='utf-8')
        say('  ' + run([W, '-I', '-X', 'utf8', T / 'photo_couleur.py', jc])[1].strip().splitlines()[-1].replace('OK couleur photos ', ''))
        for n in views: oublie_texture(n); mq(n).write_text(sig)
    views = {n: pc[n] for n in views}
else:
    for n in views:
        if (RAW / n / 'couleur_photo.txt').exists(): oublie_texture(n); (RAW / n / 'couleur_photo.txt').unlink()
say('projection des photos sur le visage')
for n in list(views):
    mq = RAW / n / 'bake_cam.txt'
    if mq.exists() and mq.read_text() != empreinte(n):
        for p_ in (RAW / n / 'v5_bake_H_auto.npz', INT / f'{who}-bake' / n / 'v5_bake_H_auto.npz', RAW / n / 'meches.txt'): p_.unlink(missing_ok=True)
    if not (RAW / n / 'v5_bake_H_auto.npz').exists():
        rc, _ = run([W, '-I', T / 'bake_vue.py', RAW / n, n, camf(n), views[n]], check=False)
        if rc: say(f'  ecartee (projection impossible) : {views[n].name}'); del views[n]
        else: mq.write_text(empreinte(n))
if not views: sys.exit('aucune photo exploitable')
(INT / who).mkdir(parents=True, exist_ok=True); (INT / 'spec' / who).mkdir(parents=True, exist_ok=True)
for label, script, d in (('albedo', 'run_albedo.py', INT / who), ('brillance', 'run_specular.py', INT / 'spec' / who)):
    jobs = [f'{views[n].as_posix()}|{(RAW / n / "cam.npz").as_posix()}|{(d / (n + ".png")).as_posix()}' for n in views if not (d / f'{n}.png').exists()]
    if jobs: say(f'Intrinsic ({label})'); run([IV, '-I', '-u', (moteur('Intrinsic') + '/') + script, *jobs])
say('projection des albedos')
for n in views:
    b = INT / f'{who}-bake' / n; b.mkdir(parents=True, exist_ok=True)
    if not (b / 'v5_bake_H_auto.npz').exists():
        for x in ('mp.json', 'sapiens_raw_0.npz', f'seg_{n}.npz'): shutil.copy(RAW / n / x, b)
        run([W, '-I', T / 'bake_vue.py', b, n, camf(n), INT / who / f'{n}.png'])
if C['meches']:
    faits = [n for n in views if not (RAW / n / 'meches.txt').exists()]
    if faits: say('retrait des meches de cheveux sur la texture')
    for n in faits:
        o_ = run([W, '-I', T / 'meches.py', RAW / n, n, camf(n), C['meches'], RAW / n, INT / f'{who}-bake' / n])[1]
        (RAW / n / 'meches.txt').write_text(o_.strip().splitlines()[-1])
spec = ','.join(f'{n}={camf(n).as_posix()}' for n in views)
extra = {}
if C['reference']:
    ref = [n for n, p in views_orig.items() if n in views and Path(C['reference']).name.lower() == p.name.lower()]
    if not ref: sys.exit(f'--reference : {C["reference"]} ne fait pas partie des photos utilisees')
    extra = {'REF': ref[0]}
jpg = tmp / 'planche.jpg'
say('assemblage, grain, sourcils')
for s_ in ('albedo_detail', 'maps_uv', 'atlas_final', 'albedo_protect'):
    run([W, '-I', '-u', S / f'{s_}.py', who, spec, jpg], **extra)
say('brillance, pores, iris')
run([W, '-I', '-u', S / 'spec_zones.py', jpg, who])
run([W, '-I', '-u', S / 'normal_pores.py', who])
run([W, '-I', '-u', S / 'iris_extract.py', jpg], TETE_IRIS=json.dumps({who: {n: p.as_posix() for n, p in views.items()}}))
yeux_ok = False
for s_ in ('left', 'right'): (MAPS / f'oeil_{s_}.png').unlink(missing_ok=True)
YEUX_GNM = FORME_GNM if C.get('yeux_gnm', 'auto') == 'auto' else bool(C['yeux_gnm'])      # auto : chaque moteur garde ses yeux (GNM : yeux GNM ; Pixel3DMM : iris extrait des photos)
if YEUX_GNM:
    o_g = [n for n in ordre_f if n in views] if P3D else list(views); gd = MAPS / 'gnm' if FORME_GNM else ajuste_gnm(o_g)
    if (gd / 'gnm.npz').exists():
        os.environ['YEUX_CHOIX'] = str(R / 'yeux_choix.json')          # iris choisi dans l'interface, s'il y en a un
        rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'gnm_yeux.py', gd / 'gnm.npz', RAW, MAPS, 'retouche' if C.get('cornee', True) else 'auto'], check=False)   # cornee : le reflet de la photo est retire, sinon il y en aurait deux
        yeux_ok = not rc; say('  ' + (o_.strip().splitlines() or ['?'])[-1])
        if yeux_ok:                                                   # pupille plus grande, iris aussi sombre que sur la photo
            [(MAPS / f'oeil_{s_}_avant.png').unlink(missing_ok=True) for s_ in ('left', 'right')]; rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'pupille.py', MAPS, json.loads((R / 'yeux_choix.json').read_text(encoding='utf-8')).get('pupille', .38) if (R / 'yeux_choix.json').exists() else C.get('pupille', .38)], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  pupille : echec, yeux gardes tels quels')
    if not yeux_ok: say('  yeux GNM impossibles, iris dessine a la place')
alb, cov = 'albedo_details.png', 'source_vue.png'
if C['freeuv']:
    say('FreeUV (zones non vues)')
    for step in ('gen', 'compose'): run([F / 'venv-freeuv/Scripts/python.exe', '-I', '-u', S / 'freeuv_run.py', step, 'apres', who])
    alb, cov = 'albedo_freeuv_apres.png', 'freeuv_apres_couverture.png'
rap = json.load(open(MAPS / 'rapport.json', encoding='utf-8')) if (MAPS / 'rapport.json').exists() else {}
order = rap.get('ordre') or rap.get('order') or []
master = next((n for n in order if n in views), next(iter(views)))
if C.get('principale') and forme_principale in views: master = forme_principale   # --principale : aussi la photo des splats et de la camera
camr = RAW / master / 'cam.npz'
if P3D: camr = RAW / forme_principale / 'cam_tete_repos.npz'
if C['sapiens']:
    say('calage Sapiens du maillage'); camr = RAW / master / 'cam_sapiens.npz'
    say('  ' + run([W, '-I', T / 'calage.py', RAW / master, C['sapiens'], camr])[1].strip().splitlines()[-1])
if C['faceanything']:
    say('Face Anything (forme du visage)')
    appui = [n for n in order if n in views and n != master] or [n for n in views if n != master]
    ns = [master] + appui[:1]; fz, marque = MAPS / 'faceanything.npz', MAPS / 'faceanything.txt'
    if not fz.exists() or not marque.exists() or marque.read_text() != ' '.join(ns):
        rc, o_ = run([(moteur('FaceAnything') + '/venv/Scripts/python.exe'), '-I', '-X', 'utf8', T / 'faceanything.py', fz, *(f'{views[n].as_posix()}|{(RAW / n / "cam.npz").as_posix()}' for n in ns)], check=False)
        if rc: fz.unlink(missing_ok=True); say('  Face Anything impossible, je continue avec FLAME seul (details : travail/journal.txt)')
        else: marque.write_text(' '.join(ns))
    if fz.exists():
        rc, o_ = run([W, '-I', T / 'calage_fa.py', RAW / master, fz, C['faceanything'], RAW / master / 'cam_faceanything.npz'], check=False)
        if rc: say('  calage impossible sur cette photo, je continue avec FLAME seul')
        else: camr = RAW / master / 'cam_faceanything.npz'; say('  ' + o_.strip().splitlines()[-1])
peau_ok = False
if C.get('peau') and P3D:
    say('peau detaillee (plis reels, albedo sans eclairage, reflets, SSS)')
    rc, o_ = run([W, '-I', T / 'peau_detail.py', O, who, forme_principale, '1.0', alb], check=False)
    if rc: say('  peau detaillee impossible, peau habituelle (details : travail/journal.txt)')
    else: alb, peau_ok = 'albedo_plis.png', True; say('  ' + o_.strip().splitlines()[-1])
elif C.get('peau'): say('  --peau va avec --forme gnm ou p3d : ignore')
alb_hd = None; import numpy as np
if str(C.get('texture', 1024)) != '1024':
    say(f"texture haute definition ({C['texture']})")
    photos_j = {n: views[n].as_posix() for n in views}
    if C.get('sr_photos'):
        say(f"  super-resolution des photos ({C.get('sr_modele', '4xNomos8kHAT-L-otf')} x4, detail infere)")
        srd = O / 'sr_photos'; srd.mkdir(exist_ok=True); jobs, srj = [], {}
        for n in views:
            bk = RAW / n / 'v5_bake_H_auto.npz'
            if not bk.exists(): continue
            z = np.load(bk); sp = z['source_px']; okb = (z['provenance'] == 1) & np.isfinite(sp).all(-1)
            if not okb.any(): continue
            u_ = np.load(RAW / n / 'cam_tete.npz')['uv']; X0_, Y0_ = max(int(u_[:, 0].min()) - 120, 0), max(int(u_[:, 1].min()) - 120, 0)
            bx = [max(int(sp[okb][:, 0].min() + X0_) - 24, 0), max(int(sp[okb][:, 1].min() + Y0_) - 24, 0), int(sp[okb][:, 0].max() + X0_) + 25, int(sp[okb][:, 1].max() + Y0_) + 25]
            o_png = srd / f"{n}_{C.get('sr_modele', '4xNomos8kHAT-L-otf')}.png"
            if not o_png.exists(): jobs.append(dict(photo=views[n].as_posix(), boite=bx, sortie=o_png.as_posix()))
            srj[n] = dict(path=o_png.as_posix(), decoupe=bx[:2], echelle=4)
        rc = 0
        if jobs:
            (srd / 'travail.json').write_text(json.dumps(jobs), encoding='utf-8')
            rc, _ = run([(moteur('DAT-SR') + '/venv/Scripts/python.exe'), '-I', T / 'sr_photo.py', C.get('sr_modele', '4xNomos8kHAT-L-otf'), srd / 'travail.json'], check=False)
        if rc or not srj: say('  super-resolution impossible, photos d origine (details : travail/journal.txt)')
        else: photos_j = srj
    pj = tmp / 'photos_hd.json'; pj.write_text(json.dumps(photos_j), encoding='utf-8')
    rc, o_ = run([W, '-I', T / 'texture_hd.py', MAPS, RAW, pj, str(C['texture']), alb, 'albedo_hd.png'], check=False)
    if rc: say('  texture HD impossible, texture 1024 (details : travail/journal.txt)')
    else:
        alb_hd = 'albedo_hd.png'
        for l in o_.strip().splitlines():
            if l.startswith(('taille utile', '  attention')): say('  ' + l.strip())
elif C.get('sr_photos'): say('  --sr-photos ne sert qu avec --texture au-dessus de 1024 : ignore')
if float(C.get('kandinsky', 0)) > 0:
    dos, cre = float(C['kandinsky']), int(C.get('kandinsky_creativite', 0))
    say(f'finition Kandinsky (detail genere, dosage {dos}, creativite {cre})')
    kx, marque = MAPS / 'albedo_kandinsky_x4.png', MAPS / 'albedo_kandinsky_x4.txt'
    sig = f'{alb} {(MAPS / alb).stat().st_mtime_ns} c{cre}'
    rc = 0
    if not kx.exists() or not marque.exists() or marque.read_text() != sig:
        KD = Path((moteur('Kandinsky')))
        rc, _ = run([KD / 'venv/Scripts/python.exe', KD / 'src/scripts/run_inference.py', '--input', MAPS / alb, '--output', kx, '--model', KD / 'models/Kandinsky-ImageSR-2.0',
                     '--upscale-factor', '4', '--creativity', str(cre), '--seed', '0'], check=False, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HOME=str(KD / 'hf_home'))
        if not rc: marque.write_text(sig)
    if rc: say('  Kandinsky impossible, sans finition (details : travail/journal.txt)')
    else:
        rc, o_ = run([W, '-I', T / 'kandinsky_finition.py', MAPS, kx, alb_hd or alb, str(dos), 'albedo_finition.png'], check=False)
        if rc: say('  finition impossible (details : travail/journal.txt)')
        else: alb_hd = 'albedo_finition.png'
if C.get('couleur'):
    rc, o_ = run([W, '-I', T / 'couleur_maps.py', MAPS / (alb_hd or alb), MAPS / 'albedo_couleur.png', json.dumps(C['couleur'])], check=False)
    if rc: say('  reglage de couleur impossible : ' + (o_.strip().splitlines() or ['?'])[-1])
    else: alb_hd = 'albedo_couleur.png'; say('couleur de la texture : ' + o_.strip().splitlines()[-1].split(' ', 2)[-1])
rend = dict(ALB=alb, COV=cov, TETE_PEOPLE=json.dumps([[who, who, camr.as_posix()]]))
if peau_ok: rend.update(TETE_NORMAL='normal_plis_pores.png', TETE_SPEC='specular_plis.png')
if C.get('levres', True):
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'levres.py', camr, MAPS, 'specular_plis.png' if peau_ok else 'specular_zones.png'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1])
dc = R / 'cils'; det = {'cils': C.get('cils', True), 'sourcils': C.get('sourcils', True), 'larme': C.get('humide', True), 'cornee': bool(C.get('cornee', True)) and yeux_ok}
if any(det.values()) or dc.exists():
    say('cils, sourcils, bord des paupieres, cornee'); rc, o_ = run([W, '-I', '-X', 'utf8', T / 'details.py', camr, MAPS / (alb_hd or alb), dc, json.dumps(det), views_orig[forme_principale], RAW / forme_principale / 'mp.json'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1])
    rend['TETE_CILS'] = ';'.join((dc / f'{n_}.npz').as_posix() for n_ in ('coin', 'paupiere', 'larme', 'sourcils', 'cils') if (dc / f'{n_}.npz').exists())
    if (dc / 'cornee.glb').exists(): rend['TETE_CORNEE'] = '1'
vue_c = forme_principale if P3D else master                      # cheveux et corps : la photo dont la camera sert au rendu (camr)
if C['cheveux']:
    cz, marque = MAPS / 'cheveux.npz', MAPS / 'cheveux.txt'
    if not cz.exists() or not marque.exists() or marque.read_text() != f'{vue_c} {SAPIENS2}':
        say('cheveux (Sapiens2)'); run([W, '-I', T / 'cheveux_extrait.py', views[vue_c], RAW / vue_c / 'cam.npz', cz]); marque.write_text(f'{vue_c} {SAPIENS2}')
    rend['CHEVEUX'] = '1'
if C.get('gnm'):
    GD = R / 'gnm'; GD.mkdir(exist_ok=True)
    vg = [master] + [n for n in views if n != master and (RAW / n / 'cam_tete_repos.npz').exists()]
    jobG = {'photos': [views[n].as_posix() for n in vg], 'focales_px': [float(np.load(RAW / n / 'cam_tete_repos.npz')['K'][0, 0]) for n in vg],
            'vues': vg, 'sortie': (GD / 'gnm.npz').as_posix()}
    mq, cam_g = GD / 'job.json', master
    if P3D and (MAPS / 'gnm/gnm.npz').exists() and (FORME_GNM or YEUX_GNM):   # deja ajuste pour la forme ou les yeux : on reprend ce calcul, avec les photos de la texture
        d_ = dict(np.load(MAPS / 'gnm/gnm.npz')); d_['photos'] = np.array([views_orig[n].as_posix() if n not in views else views[n].as_posix() for n in json.loads((MAPS / 'gnm/job.json').read_text(encoding='utf-8'))['vues']]); np.savez(GD / 'gnm.npz', **d_); cam_g = forme_principale
        mq.write_text(json.dumps({**json.loads((MAPS / 'gnm/job.json').read_text(encoding='utf-8')), 'photos': d_['photos'].tolist()}), encoding='utf-8')
    elif not (GD / 'gnm.npz').exists() or not mq.exists() or json.loads(mq.read_text(encoding='utf-8')) != jobG:
        say(f'GNM (Google) sur {len(vg)} photo(s), focales du pipeline'); mq.write_text(json.dumps(jobG), encoding='utf-8')
        rc, o_ = run([GNM_PY, '-X', 'utf8', T / 'gnm_fit.py', mq], check=False, TF_CPP_MIN_LOG_LEVEL='2', GNM_CACHE_DIR=(RAC + '/models/gnm'))
        if rc: say('  GNM impossible : ' + (o_.strip().splitlines() or ['?'])[-1]); mq.unlink(missing_ok=True)
    if (GD / 'gnm.npz').exists():
        rc, o_ = run([W, '-I', '-X', 'utf8', T / 'gnm_texture.py', GD / 'gnm.npz', GD, RAW / cam_g / 'cam_tete_repos.npz', str(int(C.get('gnm_texture', 2048))), RAW], check=False)
        say('  ' + ((o_.strip().splitlines() or ['?'])[-1] if not rc else 'texture GNM impossible : ' + (o_.strip().splitlines() or ['?'])[-1]))
sys.path.insert(0, str(T)); import splats_choix, textures_choix; splats_choix.effacer(R); textures_choix.effacer(R)      # splats et textures choisis a la demande : ils iraient avec l'ancienne tete
if C.get('sharp'):
    SP = R / 'splats'; SP.mkdir(exist_ok=True); camS = RAW / master / 'cam_tete.npz'
    jobS = dict(photo=views[master].as_posix(), cam=camS.as_posix(), focale=float(np.load(camS)['K'][0, 0]), sortie=SP.as_posix(),
                conformer=float(C.get('sharp_conformer', .7)), scene=bool(C.get('sharp_scene')), marge=.25)
    if C.get('sharp_multi') and len(views) > 1:                      # toutes les photos : la principale d'abord, les autres comblent
        jobS['vues'] = [dict(nom=n, photo=views[n].as_posix(), cam=(RAW / n / 'cam_tete.npz').as_posix(), focale=float(np.load(RAW / n / 'cam_tete.npz')['K'][0, 0]))
                        for n in [master] + [n for n in views if n != master] if (RAW / n / 'cam_tete.npz').exists()]
    marque = SP / 'travail.json'
    if not (SP / 'tete_sharp.ply').exists() or not marque.exists() or json.loads(marque.read_text()) != {**jobS, 'cam_mtime': camS.stat().st_mtime}:
        say(f'splats SHARP (photo {views[master].name}, focale {jobS["focale"]:.0f} px, conformer {jobS["conformer"]})')
        marque.write_text(json.dumps(jobS)); rc, o_ = run([SHARP_PY, '-I', '-u', T / 'sharp_tete.py', marque], check=False)
        if rc: say('  SHARP impossible : ' + (o_.strip().splitlines() or ['?'])[-1]); marque.unlink()
        else:
            marque.write_text(json.dumps({**jobS, 'cam_mtime': camS.stat().st_mtime}))
            cs_ = json.loads((SP / 'controle_sharp.json').read_text(encoding='utf-8'))
            say(f"  relief SHARP x{cs_['relief_sur_flame']:.2f} par rapport a FLAME ; ecart median {cs_['ecart_mm_avant']['median']:.1f} -> {cs_['ecart_mm_apres']['median']:.1f} mm ; {cs_['splats_tete']} splats")
            if cs_.get('multi'): say(f"  toutes les photos : {cs_['multi']['total']} splats (" + ', '.join(f'{k} {v}' for k, v in cs_['multi']['splats_gardes'].items()) + ')')
if (R / 'splats').exists():                                          # sorties d'options desactivees ou d'essais : retirees pour ne pas partir a l'export
    for x in ([] if C.get('sharp_multi') else ['tete_sharp_multi.ply', 'tete_sharp_multi_vue.npy']) + ['tete_sharp_detail.ply'] + \
             ([] if C.get('hybride', True) and C.get('splats_sapiens') else ['tete_hybride.ply', 'tete_hybride_source.npy', 'tete_hybride_brut.ply', 'tete_hybride.ply.json']):
        (R / 'splats' / x).unlink(missing_ok=True)
        for d_ in ('export', 'studio'): (R / d_ / x).unlink(missing_ok=True); (R / d_ / x.replace('.ply', '.splat')).unlink(missing_ok=True)
    if not C.get('sharp_multi') and (R / 'splats' / 'vues').exists(): shutil.rmtree(R / 'splats' / 'vues')
if C.get('splats_sapiens') or C.get('combler'):
    SP = R / 'splats'; SP.mkdir(exist_ok=True); camS = RAW / master / 'cam_tete.npz'
    jobP = dict(sapiens=(RAW / master / 'sapiens_raw_0.npz').as_posix(), cam=camS.as_posix(), sortie=SP.as_posix(), conformer=float(C.get('sharp_conformer', .7)),
                combler=bool(C.get('combler')), orientes=bool(C.get('sapiens_orientes', True)), pas=int(C.get('sapiens_pas', 2) or 0), albedo=(MAPS / alb).as_posix(), flame_uv=(RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'))
    (SP / 'travail_sapiens.json').write_text(json.dumps(jobP), encoding='utf-8')
    say('splats Sapiens2' + (' + complement FLAME' if C.get('combler') else ''))
    rc, o_ = run([W, '-I', T / 'sapiens_splats.py', SP / 'travail_sapiens.json'], check=False)
    if rc: say('  Sapiens2 splats impossibles : ' + (o_.strip().splitlines() or ['?'])[-1])
    else:
        cp_ = json.loads((SP / 'controle_sapiens.json').read_text(encoding='utf-8'))
        say(f"  {cp_['points']} splats, relief Sapiens x{cp_['relief_sur_flame']:.2f} ; ecart median {cp_['ecart_mm_avant']['median']:.1f} -> {cp_['ecart_mm_apres']['median']:.1f} mm" + (f" ; complement {cp_['comble_points']} points" if 'comble_points' in cp_ else ''))
        if C.get('hybride', True) and C.get('splats_sapiens') and (SP / 'tete_sharp.ply').exists():
            peau_ = C.get('peau_splats', 'maillage')
            if peau_ == 'maillage':
                say('peau sur le maillage recale (surfels)')
                rc, o_ = run([W, '-I', '-X', 'utf8', T / 'surfels_maillage.py', SP, json.dumps({'points': 800000, 'dense': 10, 'yeux_maillage': bool(C.get('yeux_maillage')), 'coque_mm': float(C.get('coque_cheveux_mm', 0) or 0)})], check=False)
                if rc: say('  peau sur maillage impossible, peau Sapiens2 : ' + (o_.strip().splitlines() or ['?'])[-1]); peau_ = 'sapiens'
                else:
                    mm_ = json.loads((SP / 'controle_sapiens.json').read_text(encoding='utf-8'))['maillage']
                    say(f"  {mm_['points']} surfels, espacement {mm_['espacement_mm_vu']} mm sur le vu, {mm_['espacement_mm_reste']} mm ailleurs")
            else: (SP / 'tete_maillage.ply').unlink(missing_ok=True)
            say('splats hybrides (peau ' + ('maillage' if peau_ == 'maillage' else 'Sapiens2') + ', cheveux, non vu)')
            rc, o_ = run([W, '-I', '-X', 'utf8', T / 'splats_hybride.py', SP, str(C.get('hybride_cheveux', 'sapiens')), peau_], check=False)
            if rc: say('  hybride impossible : ' + (o_.strip().splitlines() or ['?'])[-1])
            else:
                hy = json.loads((SP / 'controle_sapiens.json').read_text(encoding='utf-8'))['hybride']
                say(f"  {hy['total']} splats : maillage {hy.get('maillage', 0)}, Sapiens2 {hy['sapiens2']}, SHARP {hy['sharp']}, FLAME {hy['flame']}")
                if C.get('optim_couleur', True) and len(views) >= 2:
                    say(f'couleur des splats optimisee sur les {len(views)} photos (gsplat)')
                    shutil.copy(SP / 'tete_hybride.ply', SP / 'tete_hybride_brut.ply')
                    rc, o_ = run([W, '-I', '-X', 'utf8', T / 'optim_splats.py', R, SP / 'tete_hybride_brut.ply', SP / 'tete_hybride.ply',
                                  json.dumps({'iters': 300, 'deplacement': False, 'tailles': False, 'lr_couleur': .01, 'poids_maitre': 5, 'photos': {n: views_orig[n].as_posix() for n in views}})], check=False)
                    if rc: say('  optimisation impossible, couleur d origine : ' + (o_.strip().splitlines() or ['?'])[-1]); shutil.copy(SP / 'tete_hybride_brut.ply', SP / 'tete_hybride.ply')
                    else:
                        oc = json.loads((SP / 'tete_hybride.ply.json').read_text(encoding='utf-8'))
                        say('  psnr par photo ' + ', '.join(f'{a} -> {b}' for a, b in zip(oc['psnr_avant'], oc['psnr_apres'])) + ' ; poses corrigees ' + ', '.join(f'{m} mm' for m in oc['pose_mm'][1:]))
                else: (SP / 'tete_hybride_brut.ply').unlink(missing_ok=True)
                say('juge des splats')
                rc, o_ = run([W, '-I', '-X', 'utf8', T / 'juge_splats.py', R, SP / 'controle_splats.json', R / 'splats_juge.jpg'] + [f'{x}.ply={x}' for x in ('tete_hybride', 'tete_sapiens', 'tete_sharp', 'tete_sharp_multi') if (SP / f'{x}.ply').exists()], check=False, JUGE_PX='1024')
                if not rc:
                    for k_, d_ in json.loads((SP / 'controle_splats.json').read_text(encoding='utf-8'))['resultats'].items():
                        say(f"  {k_} : {d_['splats']} splats, {d_['mo']} Mo, psnr peau {d_['psnr_peau']}, trous en tournant {d_['trous_moyen'] * 100:.1f} %")
                else: say('  juge impossible (details : travail/journal.txt)')
        if not C.get('splats_sapiens'): (SP / 'tete_sapiens.ply').unlink(missing_ok=True)
say('rendu 3D')
for yaw, label in ((0, 'face'), (40, 'trois-quarts')):
    run([W, '-I', '-u', S / 'render_heads.py', 'still', R / f'{label}.jpg'], YAW=str(yaw), **rend)
if C['video']: run([W, '-I', '-u', S / 'render_heads.py', 'tourne' if C['mouvement'] == 'tete' else 'video', R / 'tete.mp4'], **rend)
tex = R / 'textures'; tex.mkdir(exist_ok=True)
for src, dst in ((alb_hd or alb, 'albedo.png'), ('normal_plis_pores.png' if peau_ok else 'normal_pores.png', 'normal.png'), ('specular_plis.png' if peau_ok else 'specular_zones.png', 'specular.png'),
                 ('roughness.png', 'roughness.png'), ('iris.png', 'iris.png')) + ((('sss.png', 'sss.png'),) if peau_ok else ()): shutil.copy(MAPS / src, tex / dst)
for s_ in ('left', 'right'):
    (tex / f'oeil_{s_}.png').unlink(missing_ok=True)
    if yeux_ok: shutil.copy(MAPS / f'oeil_{s_}.png', tex / f'oeil_{s_}.png')
if P3D and C.get('peau_commune', True):                                # peau refaite d'apres toutes les photos a la fois (4 photos au moins)
    fr_ = RAW / 'peau_commune.json'; fr_.write_text(json.dumps({'vues': {n: views_orig[n].as_posix() for n in views}}, ensure_ascii=False), encoding='utf-8')
    rc, o_ = run([F / 'venv-p3d/Scripts/python.exe', '-X', 'utf8', T / 'peau_commune.py', RAW, fr_, tex / 'albedo.png', tex / 'albedo.png'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if rc in (0, 3) else '  peau commune : echec, texture gardee telle quelle')
if P3D and C.get('peau_visage', True):                                 # lumiere coloree des photos et meches fines retirees de la peau
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'peau_visage.py', RAW, tex / 'albedo.png', tex / 'albedo.png'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  peau du visage : echec, texture gardee telle quelle')
if P3D and C.get('nez_peau', True):                                    # ombre du pli de l'aile du nez peinte a cote du relief
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'nez_peau.py', RAW, tex / 'albedo.png', tex / 'albedo.png'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  pli du nez : echec, texture gardee telle quelle')
if P3D and C.get('peau_yeux', True):                                   # cils peints, sourcil qui depasse, meches : retires de la peau autour des yeux
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'peau_yeux.py', RAW, tex / 'albedo.png', tex / 'albedo.png', R / 'cils'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  peau des yeux : echec, texture gardee telle quelle')
if P3D and C.get('levres_teinte', False):                              # couleur des levres : meme rapport a la peau que sur les photos ; coupe par defaut, aucun gain mesure sur deux tetes
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'levres_teinte.py', RAW, tex / 'albedo.png', tex / 'albedo.png'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  teinte des levres : echec, texture gardee telle quelle')
if yeux_ok:                                                          # studio et export : les yeux sont poses dans la texture
    rc, o_ = run([W, '-I', '-X', 'utf8', T / 'gnm_yeux.py', 'cuire', tex / 'albedo.png', MAPS, camr], check=False)
    if rc: say('  yeux non poses dans la texture (details : travail/journal.txt)')
if P3D and C.get('pli_paupiere', True):                                 # pli de la paupiere du haut : trouve sur la photo principale, grave dans la normal map
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'pli_paupiere.py', RAW, views_orig[forme_principale], tex, '{}', '--neuf'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1] if not rc else '  pli de paupiere : echec, relief garde tel quel')
CO = R / 'corps'                                                     # corps raccorde a cette tete : un ancien corps ne va plus avec une tete refaite
if CO.exists():
    for x in ('corps.glb', 'corps.npz', 'corps.json', 'gnm_rgba.png', 'gnm_n.png', 'gnm_mr.png', 'tete_col.npz', 'tete_albedo.png', 'corps_specular.png', 'corps_specular_2k.png', 'corps_normal_detail.png', 'corps_couleur_base.png', 'corps_couleur_8k.png', *(f'{h}.{e}' for h in ('haut', 'bas', 'chaussures') for e in ('glb', 'npz'))): (CO / x).unlink(missing_ok=True)
(R / 'corps.jpg').unlink(missing_ok=True)
if C['corps'] and C.get('corps_moteur') == 'gnm':                           # GNM Body : depuis les mesures, sans photo
    say('corps : GNM Body ajuste sur les mesures'); rc, o_ = run([W, '-I', '-X', 'utf8', T / 'gnm_corps.py', R, O / 'corps_gnm', '--raccord', CO], check=False)
    if rc: say('  corps impossible, je continue sans : ' + (o_.strip().splitlines() or ['?'])[-1]); (CO / 'corps.glb').unlink(missing_ok=True); (CO / 'corps.json').unlink(missing_ok=True)
    else:
        for l_ in o_.splitlines():
            if ' : vise ' in l_: say('  ' + l_)
elif C['corps'] and C.get('corps_moteur') == 'anny':                        # Anny : curseurs de la page, sans photo
    import anny_corps, mesures
    say('corps : Anny regle par les curseurs'); o_, rc = 'Anny n’est pas installe : bouton « Installer Anny » a l’etape Corps', 1
    if anny_corps.pret():
        cfa = O / 'corps_anny.json'; cfa.parent.mkdir(exist_ok=True); cfa.write_text(json.dumps({k: C[k] for k in anny_corps.CURSEURS}), encoding='utf-8'); st_ = mesures.lire(R).get('stature_cm')
        rc, o_ = run([anny_corps.python(), '-I', '-X', 'utf8', T / 'anny_corps.py', cfa, O / 'corps_anny', *(['--stature-cm', str(st_)] if st_ else [])], check=False)
        for l_ in o_.splitlines():
            if l_.startswith('stature '): say('  ' + l_)
        if not rc: rc, o_ = run([W, '-I', '-X', 'utf8', T / 'anny_corps.py', '--raccord', O / 'corps_anny', CO, R], check=False)
    if rc: say('  corps impossible, je continue sans : ' + (o_.strip().splitlines() or ['?'])[-1]); (CO / 'corps.glb').unlink(missing_ok=True); (CO / 'corps.json').unlink(missing_ok=True)
elif C['corps']:
    phc = [Path(x) for x in (C.get('photos_corps') or [])] or [views_orig[n] for n in views]; CT = O / 'corps'; CT.mkdir(exist_ok=True); cle = [[x.as_posix(), x.stat().st_size, x.stat().st_mtime_ns] for x in phc if x.is_file()]; mq = CT / 'cle.json'; rc = 0
    if not (CT / 'morpho.npz').exists() or not mq.exists() or json.loads(mq.read_text(encoding='utf-8')) != cle:
        say(f'corps : morphologie devinee sur {len(cle)} photo(s)'); mq.unlink(missing_ok=True); [x.unlink() for x in CT.glob('p*.*')]; (CT / 'morpho.npz').unlink(missing_ok=True)
        rc, o_ = run([W, '-I', '-X', 'utf8', T / 'corps_photos.py', CT, *(c_[0] for c_ in cle)], check=False)
        if rc: say('  corps impossible, je continue sans : ' + (o_.strip().splitlines() or ['?'])[-1])
        else:
            mq.write_text(json.dumps(cle), encoding='utf-8'); import re as _re
            (CT / 'cadre.json').write_text(json.dumps([int(x) for x in _re.findall(r'corps dans le cadre (\d+) %', o_)]))
    if not rc:
        vu_ = json.loads((CT / 'cadre.json').read_text()) if (CT / 'cadre.json').exists() else []
        if vu_ and max(vu_) < 50: say(f'  attention : au mieux {max(vu_)} % du corps dans le cadre, la morphologie sera surtout un corps moyen')
        ech = {}
        if C.get('corps_echelle', True):                              # taille du corps : mesuree sur les photos du corps, sinon celle de la tete du modele
            [(CT / x).unlink(missing_ok=True) for x in ('echelle.json', 'commun.npz')]; rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'corps_echelle.py', CT, camr, 'commun'], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1][:200])
            if (CT / 'commun.npz').exists(): ech = {'commun': (CT / 'commun.npz').as_posix()}                             # tete et corps regles ensemble
            elif (CT / 'echelle.json').exists(): ech = {'echelle': json.loads((CT / 'echelle.json').read_text(encoding='utf-8'))['echelle']}      # secours : rapport des distances
        say('corps : raccord a la tete et texture'); rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'corps_construit.py', CT, camr, tex / 'albedo.png', CO, json.dumps({'taille': int(C.get('corps_texture', 4096)), **ech})], check=False)
        if rc:
            say('  corps impossible, je continue sans : ' + (o_.strip().splitlines() or ['?'])[-1])
            for x in ('corps.json', 'tete_col.npz', 'tete_albedo.png', 'corps.glb'): (CO / x).unlink(missing_ok=True)
        else:
            for l_ in o_.splitlines():
                if l_.startswith(('tete :', 'raccord')): say('  ' + l_)
            rc, o_ = run([W, '-I', '-X', 'utf8', T / 'corps_peau.py', CO], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1][:200])
            run([W, '-I', '-X', 'utf8', T / 'corps_rendu.py', CO, camr, CO / 'tete_albedo.png', R / 'corps.jpg', '0,45,90,180', 'corps'], check=False)
if C.get('visionneuse', True):
    rc, o_ = run([W, '-I', T / 'visionneuse_export.py', R, who, camr], check=False, **({'VIS_ALB': alb_hd} if alb_hd else {}))
    say('visionneuse : ' + ((R / 'visionneuse' / 'index.html').as_posix() + '  (servir avec : tete/serveur_local.py ' + (R / 'visionneuse').as_posix() + ')' if not rc else 'impossible (details : travail/journal.txt)'))
if C.get('export'):
    rg = dict(formats=C['export'], **{k: C[k] for k in ('echelle', 'rotation_deg', 'translation_m', 'unite') if C.get(k) is not None})
    rc, o_ = run([W, '-I', T / 'export_tete.py', R, who, camr, json.dumps(rg)], check=False)
    say('export : ' + ((o_.strip().splitlines() or ['?'])[-1] if not rc else 'impossible (details : travail/journal.txt)'))
(R / 'reglages.json').write_text(json.dumps({**C, 'photos': [views_orig[n].name for n in views], 'vues': {n: views_orig[n].as_posix() for n in views}, 'focales_px': {views_orig[n].name: float(__import__('numpy').load(RAW / n / 'cam.npz')['K'][0, 0]) for n in views}}, indent=2, ensure_ascii=False), encoding='utf-8')
if P3D and C.get('groom', True):                                  # cheveux en meches (SAFE-Hair) : couche du studio et Groom Alembic pour Unreal
    say('cheveux en meches (SAFE-Hair)'); rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'groom.py', R], check=False); say('  ' + (o_.strip().splitlines() or ['?'])[-1][:300] if not rc else '  cheveux en meches impossibles, je continue sans : ' + (o_.strip().splitlines() or ['?'])[-1][:300])
else: [(R / 'cheveux' / f_).unlink(missing_ok=True) for f_ in ('meches.glb', 'cheveux.abc', 'meches.npz', 'meches.json')]      # d'anciens cheveux n'iraient plus avec une tete refaite
SPL = splats_choix.demandes(C)                                    # moteurs choisis a la creation, un ou plusieurs
if 'avatar' not in SPL: (R / 'splats' / 'avatar_photo.ply').unlink(missing_ok=True); (R / 'studio' / 'avatar_photo.splat').unlink(missing_ok=True)      # il n'irait plus avec une tete refaite
for SPL in SPL if P3D else ():                                        # tete complete en splats, avec la lumiere des photos : a regarder, le maillage reste la sortie a exporter
    say(f'tete en splats ({SPL})'); rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', *splats_choix.commande_creation(R, SPL, C)], check=False); say(('  splats impossibles, je continue sans : ' if rc else '  ') + (o_.strip().splitlines() or ['?'])[-1][:300])
if P3D: autres_mesh()
if P3D and C.get('controle_yeux', True):                          # l'oeil affiche, compare a la photo principale
    rc, o_ = run([W, '-I', '-W', 'ignore', '-X', 'utf8', T / 'controle_yeux.py', who], check=False); f_ = R / 'controle/controle_yeux.json'
    if rc or not f_.exists() or 'ecarts' not in o_ and '==' not in o_: say('controle des yeux impossible (details : travail/journal.txt)')
    else:
        q_ = json.loads(f_.read_text(encoding='utf-8')); say(f"controle des yeux : {len(q_['alertes'])} alerte(s), image dans controle/controle_yeux.jpg"); [say('  ' + x) for x in q_['alertes']]
say(f'fini : {R}')

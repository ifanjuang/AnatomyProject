"""Emplacements des outils et ressources externes, a un seul endroit. Chaque valeur peut etre remplacee par une variable
d'environnement ; ATELIER_RACINE donne la racine commune, TETE_<CLE> une valeur seule (ex. TETE_FLAME_ZIPS). Aucune photo ni sortie ici."""
import os, subprocess
from pathlib import Path
CODE = Path(__file__).resolve().parents[1].as_posix()                       # dossier qui contient tete/ et scripts/
RAC = os.environ.get('ATELIER_RACINE', Path(CODE).parent.as_posix()).replace('\\', '/').rstrip('/')   # racine des outils externes, des modeles et des sorties
_S = Path(CODE).parents[1] / 'generation' / 'sharp2'
SHARP2 = os.environ.get('TETE_SHARP2', _S.as_posix() if _S.is_dir() else RAC + '/AnatomyProject-9F/generation/sharp2')
def _vcvars():
    """vcvars64.bat : TETE_VCVARS, sinon le Visual Studio signale par vswhere (il peut etre sur un autre disque), sinon l'emplacement habituel."""
    d = os.environ.get('TETE_VCVARS')
    if d: return d
    fin = '/VC/Auxiliary/Build/vcvars64.bat'; d = 'C:/Program Files/Microsoft Visual Studio/18/Community' + fin
    w = os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)') + '/Microsoft Visual Studio/Installer/vswhere.exe'
    if os.path.isfile(d) or not os.path.isfile(w): return d
    try: L = subprocess.run([w, '-all', '-products', '*', '-property', 'installationPath', '-utf8'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20).stdout.splitlines()
    except (OSError, subprocess.SubprocessError): return d
    return next((x.strip().replace('\\', '/') + fin for x in L if x.strip() and os.path.isfile(x.strip() + fin)), d)


VCVARS = _vcvars()
CUDA = os.environ.get('TETE_CUDA', os.environ.get('CUDA_PATH', 'C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v12.8')).replace('\\', '/')
EDGE = os.environ.get('TETE_EDGE', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
_D = {
    'FACE3D': (RAC + '/Face3D'),
    'DONNEES': (RAC + '/Face3D/tete'),                                   # fichiers tires des modeles, absents du depot, communs a toutes les versions installees
    'FLAME_ZIPS': (RAC + '/FLAME/zips'),
    'FLAME_ASSETS': (RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'),
    'P3D_TRAVAIL': (RAC + '/Face3D/p3d_work'),
    'IRBSM': RAC + '/irbsm', 'IRBSM_PYTHON': RAC + '/irbsm/venv/Scripts/python.exe',
    'LIRBSM': RAC + '/local-irbsm', 'LIRBSM_PYTHON': RAC + '/local-irbsm/venv/Scripts/python.exe',
    'P3D_PYTHON': (RAC + '/Face3D/venv-p3d/Scripts/python.exe'),
    'WORKER_PYTHON': (RAC + '/AnatomyProject-9F/generation/sharp2/.sharp2-worker/Scripts/python.exe'),
    'MP_PYTHON': (RAC + '/Face3D/venv-mp/Scripts/python.exe'),
    'TMP': (RAC + '/Face3D/tmp'),
    'FA_PYTHON': (RAC + '/DenseMarks/venv/Scripts/python.exe'),
    'FA_PKGS': (RAC + '/FaceAlign/pkgs'),
    'FLAME_LMK68': (RAC + '/Face3D/MICA/data/FLAME2020/landmark_embedding.npy'),
    'ARCFACE': (RAC + '/models/insightface/glintr100.onnx'),            # InsightFace, antelopev2
    # analyse des photos et videos (analyse.py) : poids au format d'origine, vocabulaire CLIP (vocab.json et merges.txt)
    'SAM3': (RAC + '/models/sam3/sam3.1_multiplex_fp16.safetensors'), 'CLIP_VOCAB': (RAC + '/models/clip_vocab'),
    # moteurs de tete externes (moteurs.py) : un depot et un python chacun, installes a part
    'UIKA': (RAC + '/UIKA'), 'UIKA_PYTHON': (RAC + '/UIKA/venv/Scripts/python.exe'),
    'GSAVATAR': (RAC + '/GaussianAvatar/code'), 'GSAVATAR_PYTHON': (RAC + '/GaussianAvatar/venv/Scripts/python.exe'),
    'ORBITE360': (RAC + '/InfiniSplat/code/InfiniSplat_v3'), 'ORBITE360_PYTHON': (RAC + '/InfiniSplat/venv/Scripts/python.exe'),      # orbite MiniMax H3 puis InfiniSplat v3
    'FACELIFT': (RAC + '/FaceLift'), 'FACELIFT_PYTHON': (RAC + '/FaceLift/venv/Scripts/python.exe'),
    'METAHUMAN_DNA': '', 'GNM_TETE': (RAC + '/models/gnm/v4_0/gnm_head.npz'),      # expressions_mh.py : SKM_Face.dna d'Unreal (Plugins/MetaHuman/MetaHumanCoreTechLib/Content/ArchetypeDNA)
    'CAP4D': (RAC + '/cap4d'), 'CAP4D_PYTHON': (RAC + '/cap4d/venv/Scripts/python.exe'),
    'PIXEL3DMM': next((p for p in (RAC + '/pixel3dmm', RAC + '/Face3D/pixel3dmm') if os.path.isdir(p)), RAC + '/pixel3dmm'), 'BASH': 'bash',
    'FACEANYTHING': (RAC + '/FaceAnything/src'), 'FACEANYTHING_PYTHON': (RAC + '/FaceAnything/venv/Scripts/python.exe'),   # installation que tete.py utilise deja
    'UVFACEFUSION': (RAC + '/UVFaceFusion'), 'UVFACEFUSION_PYTHON': (RAC + '/UVFaceFusion/venv/Scripts/python.exe'),
    **{k + s: RAC + '/' + d + fin for k, d in (('VGGTFACE', 'vggtface'), ('LAM', 'LAM'), ('IGA', 'InstantGaussianAvatar'), ('GAGAVATAR', 'GAGAvatar'), ('SAFEHAIR', 'SAFE-Hair/SAFE-Hair'),
                                                ('LHMPP', 'LHM-plusplus'), ('PSHUMAN', 'PSHuman')) for s, fin in (('', ''), ('_PYTHON', '/venv/Scripts/python.exe'))},
    # generation et multi-vues : les scripts sont dans ce depot et tournent avec le python du worker
    'REALDENSE': (RAC + '/Face3D/RealDenseFace'), 'REALDENSE_PYTHON': (RAC + '/Face3D/venv-rdf/Scripts/python.exe'),
    **{k + s: RAC + '/' + d + fin for k, d in (('UP2YOU', 'UP2You'), ('ETCHX', 'ETCH-X')) for s, fin in (('', ''), ('_PYTHON', '/venv/Scripts/python.exe'))},
    **{k + s: RAC + '/' + d + fin for k, d in (('GTAVATAR', 'GTAvatar'), ('PERSONA', 'PERSONA_RELEASE'), ('DISCO4D', 'Disco4D'), ('SPARK', 'SPARK')) for s, fin in (('', ''), ('_PYTHON', '/venv/Scripts/python.exe'))},
    # ComfyUI local, pour agrandir (comfy_local.py) : dossier de main.py, son python, site-packages en plus, dossier models
    'COMFY': RAC + '/ComfyUI', 'COMFY_PYTHON': RAC + '/ComfyUI/.venv/Scripts/python.exe', 'COMFY_PAQUETS': '', 'COMFY_MODELES': os.environ.get('TETE_COMFY', RAC + '/ComfyUI') + '/models',
    'WEBAVATAR': (RAC + '/webavatar'), 'WEBAVATAR_PYTHON': (RAC + '/webavatar/.venv/Scripts/python.exe'),      # « uv sync » crée .venv
    'SIPP': (Path(CODE) / 'tete').as_posix(),                                            # le client est ici ; SIPP tourne a part (docker)
    'ORBITE': SHARP2, 'MULTIVUES': (Path(CODE).parent / 'splats_multivues').as_posix(), 'ARTIFIXER': (RAC + '/ArtiFixer'),
}
_D.update({k + '_PYTHON': os.environ.get('TETE_WORKER_PYTHON', _D['WORKER_PYTHON']) for k in ('ORBITE', 'MULTIVUES', 'ARTIFIXER', 'SIPP')})
CH = {k: os.environ.get('TETE_' + k, v) for k, v in _D.items()}
WORKER = CH['WORKER_PYTHON']
SORTIE = os.environ.get('TETE_SORTIE', RAC + '/TESTS/Outputs/tetes')
# photos deposees, videos et reglages de chaque tete : communs aux versions installees, sinon a cote du code
PHOTOS = os.environ.get('TETE_PHOTOS') or (RAC + '/Face3D' if Path(RAC, 'Face3D').is_dir() else CODE) + '/ui_photos'


def donnee(nom):
    """fichier tire des modeles (README, « À fournir soi-même ») : a cote du code, sinon dans TETE_DONNEES, qui survit aux mises a jour. Sert aussi a l'ecrire."""
    ici = Path(CODE) / 'tete' / nom
    return ici if ici.is_file() or not Path(CH['DONNEES']).is_dir() else Path(CH['DONNEES']) / nom

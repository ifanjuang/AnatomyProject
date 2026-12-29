"""Dépendances d'un moteur externe : dépôt à un commit fixé, environnement Python isolé, paquets de ses requirements*.txt.
usage : installe.py <moteur> <tout|depot|env|paquets|paquet:NOM|web:FICHIER|outil:NOM> [--simuler]
Chaque élément s'installe, se met à jour ou se réinstalle séparément ; « tout » installe ce qui manque, et
réinstalle les paquets s'il ne manque rien. Seuls le dépôt et l'environnement créés ici sont modifiés : une
installation faite à la main (ex. FaceAnything, RealDenseFace) est lue, jamais touchée. Les poids ne sont téléchargés que pour LAM et GAGAvatar.
Pour FaceLift, LAM et GAGAvatar, RECETTES reprend les étapes écrites par leurs dépôts aux commits fixés. Aucune n'a été
essayée sur GPU ; les autres moteurs n'ont que leurs requirements*.txt."""
import json, os, re, shutil, stat, subprocess, sys, tarfile, urllib.request
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent)); import chemins, moteurs

# moteur : (dépôt GitHub, commit relevé le 24 décembre 2026, sous-modules). Orbite H3, Orbite 360 (InfiniSplat et ComfyUI déposés à part) et Multi-vues : scripts de ce dépôt.
DEPOTS = {
    'uika': ('robbyant-research/UIKA', 'c539f41df842ff21faba49cd60e65e73774e8fbd', False),
    'facelift': ('weijielyu/FaceLift', '0a9420c1480db1e22daa6dee192b76a013295992', False),
    'cap4d': ('felixtaubner/cap4d', '1f25e99702ab5c0b38aa5e195fdd6cd963fa528c', False),
    'faceanything': ('kocasariumut/FaceAnything', '2fb31d11cfa0d750e53c2acaf2c2fda469704ee7', False),
    'uvfacefusion': ('grignarder/UVFaceFusion', 'f2b55d6f85393fe9a562fba89418c93b4dce9f5b', False),
    'realdense': ('LinzhouLi/RealDenseFace', 'a95f913d5a4ecd6057e4f50842398554cce2656e', False),
    'up2you': ('zcai0612/UP2You', '626ed9fb63edc095ad63336c4e8887d83069c9ab', False),
    'etchx': ('XiaobenLi00/ETCH-X', '3765f6f6e5bd9c8688598e323d3972714f6403ee', False),
    'gsavatar': ('aipixel/GaussianAvatar', '76cfa88ab52304dac05b08a79c2937f077e7d2fc', False),
    'vggtface': ('grignarder/vggtface', 'ef3c7119bbf22acfed7ea9407107d09ea94668fa', False),
    'lam': ('aigc3d/LAM', '339573649dd93df4cba8093a964e85a80d1b61f3', False),
    'iga': ('RaymondJiangkw/InstantGaussianAvatar', 'be107e579f0434cc7f88f9abbaeab36ba99a2cb6', False),
    'worldmirror3': ('Wang-pengfei/WorldMirror-3', 'bd46530fb78c7a935595ef8f376ab704ce67e4bf', False),
    'worldmirror': ('Tencent-Hunyuan/HY-World-2.0', 'df9988efb87bfc0f4947eb3889411cf957478b06', False),
    'gagavatar': ('xg-chu/GAGAvatar', '8aa3ddfcd4416aa2434a0ef4c533fd2a6570bbb6', True),
    'safehair': ('SAFE-Hair/Code', '6d0bada7f0a3f9011337b60675db60b3df7c990c', False),
    'lhmpp': ('aigc3d/LHM-plusplus', '906b5d9fb967ab42efb92f6fa55bf22cac86b653', True),
    'pshuman': ('pengHTYX/PSHuman', 'f2a635126dca3bf0526b4a08723cb84a79b57cab', False),
    'gtavatar': ('KelianB/GTAvatar', '0e30359a56f5db7c4c93b125febc2bbf02c329e4', True),
    'persona': ('mks0601/PERSONA_RELEASE', '0461b6749950f8966c0e5be4085e90c9fc199a30', False),
    'disco4d': ('disco-4d/Disco4D', '8355f14154a66ed888d46fb4d03966e1c34a715e', False),
    'spark': ('KelianB/SPARK', '715fd308bf4b9b5ee365841a7439f0c58b966a11', True),
    'webavatar': ('1231234zhan/webavatar', '1dbe0206025b4d7d229e4acb3cf5b20bee9d64cc', False),
    'sipp': ('biomac-group/sipp2', 'c337cd8506b62c47afc304be1510f332f111e169', False),
    'artifixer': ('nv-tlabs/ArtiFixer', '753543c2b39090c54517b8ed59f7f7c72fffbd6d', True),
}
TORCH = 'https://download.pytorch.org/whl/'
# FaceLift : setup_env.sh ; LAM : install_cu118.sh et WINDOWS_INSTALL.md (CUDA 11.8, Python 3.10). GAGAvatar installe par
# conda (environment.yml) : pas de recette pip, seuls ses poids sont pris en charge.
RECETTES = {
    'facelift': {'python': '3.10', 'torch': (['torch==2.4.0', 'torchvision==0.19.0'], 'cu124'), 'sans_deps': ['facenet-pytorch'],
                 'sources': [('diff-gaussian-rasterization', 'https://github.com/graphdeco-inria/diff-gaussian-rasterization@59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d')],
                 'paquets': ['packaging==24.2', 'typing-extensions==4.14.0', 'transformers==4.44.2', 'diffusers[torch]==0.30.3', 'huggingface-hub==0.35.3', 'xformers==0.0.27.post2',
                             'accelerate==0.33.0', 'Pillow==10.4.0', 'opencv-python==4.10.0.84', 'scikit-image==0.21.0', 'lpips==0.1.4', 'facenet-pytorch', 'rembg==2.0.69', 'onnxruntime==1.23.2', 'wheel==0.45.1', 'numpy==1.26.4', 'matplotlib==3.7.5',
                             'scikit-learn==1.3.2', 'einops==0.8.0', 'jaxtyping==0.2.19', 'pytorch-msssim==1.0.0', 'easydict==1.13', 'pyyaml==6.0.2', 'wandb==0.19.1', 'termcolor==2.4.0', 'plyfile==1.0.3',
                             'tqdm', 'gradio==5.49.1', 'videoio==0.3.0', 'ffmpeg-python==0.2.0'],
                 'notes': ['poids (10 Go) : téléchargés par FaceLift au premier lancement, dans son dossier']},
    'gsavatar': {'python': '3.10', 'torch': (['torch==2.4.0', 'torchvision==0.19.0'], 'cu124'),
                 'sources': [('diff-gaussian-rasterization', 'https://github.com/graphdeco-inria/diff-gaussian-rasterization@59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d')],
                 'paquets': ['numpy==1.26.4', 'scipy==1.15.3', 'opencv-python==4.10.0.84', 'Pillow==10.4.0', 'lpips==0.1.4', 'trimesh', 'tqdm', 'wheel==0.45.1'],
                 'notes': ['à déposer soi-même : assets.zip (16,5 Mo, lien Google Drive de leur page), à extraire dans assets/ du dépôt',
                           'à déposer soi-même : SMPL_NEUTRAL, SMPL_FEMALE ou SMPL_MALE, en .npz ou .pkl (SMPL 1.1.0, compte gratuit sur https://smpl.is.tue.mpg.de, licence à accepter), dans assets/smpl_files/smpl/']},
    'webavatar': {'python': '3.10', 'torch': (['torch==2.4.1', 'torchvision==0.19.1'], 'cu121'),
                  'notes': ['le reste des paquets est décrit par leur pyproject.toml : « pip install uv » puis « uv sync » dans le dépôt', 'compiler PointInterpolant (AnimatableGaussians) et le placer dans script/']},
    # Essaye sur GPU sous Windows (torch 2.7.1, CUDA 12.8) : un seul environnement sert a LAM, UIKA, GAGAvatar et WorldMirror 2, choisi ensuite dans leurs reglages.
    'lam': {'python': '3.10', 'torch': (['torch==2.3.0', 'torchvision==0.18.0', 'torchaudio==2.3.0', 'xformers==0.0.26.post1'], 'cu118'),
            'notes': ['Windows : leur guide part de la branche feat/windows et de Visual Studio 2019 (scripts/install/WINDOWS_INSTALL.md)',
                      'compiler FaceBoxesV2 : python build.py build_ext --inplace dans external/landmark_detection/FaceBoxesV2/utils/, sans les options -Wno sous Windows',
                      'environnement commun qui marche sous Windows : docs/MOTEURS.md, « Environnement commun des têtes »']},
}
HF = 'https://huggingface.co/'
# poids : (adresse, chemin dans le dépôt, taille en octets relevée le 24 décembre 2026, archive à extraire, mention)
TELECHARGE = {
    'lam': [(HF + '3DAIGC/LAM-20K/resolve/main/model.safetensors', 'model_zoo/lam_models/releases/lam/lam-20k/step_045500/model.safetensors', 2356556212, False, ''),
            (HF + '3DAIGC/LAM-20K/resolve/main/config.json', 'model_zoo/lam_models/releases/lam/lam-20k/step_045500/config.json', 1109, False, ''),
            (HF + '3DAIGC/LAM-assets/resolve/main/LAM_assets.tar', 'tmp/LAM_assets.tar', 297328640, True, ''),
            (HF + '3DAIGC/LAM-assets/resolve/main/thirdparty_models.tar', 'tmp/thirdparty_models.tar', 969072640, True, '')],
    'gagavatar': [(HF + 'xg-chu/GAGAvatar/resolve/main/assets/FLAME_with_eye.pt', 'assets/FLAME_with_eye.pt', 26819643, False, 'licence FLAME à accepter sur https://flame.is.tue.mpg.de'),
                  (HF + 'xg-chu/GAGAvatar/resolve/main/assets/canonical.obj', 'assets/canonical.obj', 297742, False, ''),
                  (HF + 'xg-chu/GAGAvatar/resolve/main/assets/GAGAvatar.pt', 'assets/GAGAvatar.pt', 747434426, False, ''),
                  (HF + 'xg-chu/GAGAvatar/resolve/main/demos.tar', 'demos/demos.tar', 42147840, True, '')],
}
SANS_ENV = {'sipp', 'artifixer'}          # SIPP tourne sous Docker ; ArtiFixer est lancé par le python du worker


MARQUE = 'atelier-installe'              # posée dans .git/ et dans l'environnement : ce que l'atelier a le droit de modifier
# une ligne simple « nom[extra] spécification » ; options, URL et chemins restent à installer à la main
PAQUET = re.compile(r'([A-Za-z0-9][A-Za-z0-9._-]*)(\[[A-Za-z0-9._,-]+\])?\s*((?:[<>=!~]=?\s*[A-Za-z0-9.*+!_-]+\s*,?\s*)*)(;[^#]*)?')
VERSIONS = ('import json,sys\nfrom importlib import metadata\nr={}\nfor n in sys.argv[1:]:\n try: r[n]=metadata.version(n)\n'
            ' except Exception: r[n]=None\nprint(json.dumps(r))')


# outils du poste. Identifiants winget relevés dans microsoft/winget-pkgs le 24 décembre 2026.
WINGET = {'git': 'Git.Git', 'ffmpeg': 'Gyan.FFmpeg', 'python': 'Python.Python.3.10', 'conda': 'Anaconda.Miniconda3',
          'cuda': 'Nvidia.CUDA', 'msvc': 'Microsoft.VisualStudio.2022.BuildTools', 'docker': 'Docker.DockerDesktop'}
# moteur : ce que sa recette ou son dépôt demande en plus de git et du pilote NVIDIA
BESOINS = {'facelift': {'python': '3.10', 'cuda': '12.4', 'msvc': '', 'ffmpeg': ''}, 'lam': {'python': '3.10', 'cuda': '11.8', 'msvc': ''}, 'gagavatar': {'conda': '', 'cuda': '', 'msvc': ''},
           'gsavatar': {'python': '3.10', 'cuda': '12.4', 'msvc': ''}, 'sipp': {'docker': ''}, 'gtavatar': {'linux': ''}, 'persona': {'linux': ''}, 'disco4d': {'linux': ''}, 'webavatar': {'linux': '', 'python': '3.10', 'cuda': '12.1'}}


def sortie_de(*argv):
    try: r = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    except (OSError, subprocess.TimeoutExpired): return None
    return r.stdout.strip() if not r.returncode else None


def python_de(version):
    """commande qui lance ce Python, ou None : « py » ne connait que ceux inscrits par leur installateur, d'où les dossiers habituels"""
    if shutil.which('py') and sortie_de('py', f'-{version}', '-c', 'import sys;print(sys.version.split()[0])'): return ['py', f'-{version}']
    n = 'Python' + version.replace('.', '')
    for r in (os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA') and os.environ['LOCALAPPDATA'] + '/Programs/Python'):
        if r and (Path(r) / n / 'python.exe').is_file(): return [str(Path(r) / n / 'python.exe')]
    w = shutil.which(f'python{version}'); return [w] if w else None


def trouve(outil, version=''):
    """ce qui est installé (texte), ou None"""
    if outil in ('git', 'ffmpeg', 'docker'): return shutil.which(outil)
    if outil == 'conda': return shutil.which('conda') or os.environ.get('CONDA_EXE')
    if outil == 'pilote': return sortie_de('nvidia-smi', '--query-gpu=name,driver_version', '--format=csv,noheader')
    if outil == 'python': p = python_de(version); return p and sortie_de(*p, '-c', 'import sys;print(sys.version.split()[0])')
    if outil == 'cuda':
        noms = [f'CUDA_PATH_V{version.replace(".", "_")}'] if version else ['CUDA_PATH']
        racine = next((os.environ[n] for n in noms if os.environ.get(n)), None)
        nvcc = str(Path(racine) / 'bin/nvcc') if racine else shutil.which('nvcc')
        v = nvcc and re.search(r'release (\d+\.\d+)', sortie_de(nvcc, '--version') or '')
        return v[1] if v and (not version or v[1] == version) else None
    if outil == 'msvc':
        vw = Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)')) / 'Microsoft Visual Studio/Installer/vswhere.exe'
        r = sortie_de(str(vw), '-products', '*', '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64', '-property', 'displayName') if vw.is_file() else None
        return r or (chemins.VCVARS if Path(chemins.VCVARS).is_file() else None)


def prerequis(m, cherche=None):
    """outils du poste pour ce moteur ; « Installer » seulement si winget sait le faire"""
    cherche = cherche or trouve; B = BESOINS.get(m, {}); winget = shutil.which('winget'); L = []
    for o, v in [('git', ''), ('pilote', ''), *((o, v) for o, v in B.items() if o != 'linux')]:
        nom = {'git': 'git', 'pilote': 'Pilote NVIDIA', 'ffmpeg': 'ffmpeg', 'python': f'Python {v}', 'conda': 'conda', 'docker': 'Docker', 'msvc': 'Outils C++ de Visual Studio (compilations)',
               'cuda': f'CUDA Toolkit {v} (compilations)'.replace('  ', ' ')}[o]
        vu = cherche(o, v)
        if vu: etat, action = str(vu).splitlines()[0], None
        elif winget and o in WINGET: etat, action = 'absent', 'Installer'
        else: etat, action = 'absent, à installer à la main', None
        if not vu and o == 'msvc': etat += ' ; puis cocher « Développement Desktop en C++ » dans Visual Studio Installer' + (' (LAM indique Visual Studio 2019)' if m == 'lam' else '')
        L.append({'cle': f'outil:{o}', 'nom': nom, 'etat': etat, 'action': action})
    if 'linux' in B and sys.platform == 'win32': L.append({'cle': 'outil:linux', 'nom': 'Linux', 'etat': 'ce moteur vise Linux : WSL2 à mettre en place à la main (wsl --install)', 'action': None})
    return L


def dossiers(m):
    """(nom du dépôt, commit, sous-modules, dossier du clone, python du moteur)"""
    if m not in DEPOTS: raise ValueError('ce moteur n’a pas de dépôt à installer')
    d, py = moteurs.installation(m)
    if m == 'sipp': d = Path(chemins.RAC) / 'sipp2'
    elif m == 'safehair' and d.name == 'SAFE-Hair': d = d.parent          # le dépôt contient le sous-dossier SAFE-Hair/
    return (*DEPOTS[m], d, py)


def requis(m):
    """(paquets simples des requirements*.txt [(nom, ligne, fichier)], lignes à installer à la main)"""
    d, _ = dossiers(m)[3:]; R = RECETTES.get(m, {}) if d.is_dir() and any(d.iterdir()) else {}; main, vus = list(R.get('notes', [])), set()
    L = [(PAQUET.fullmatch(l)[1], l, 'recette') for l in [*R.get('torch', ([],))[0], *R.get('paquets', [])]]
    L += [(n, f'{n} @ git+{ref}', 'recette') for n, ref in R.get('sources', [])]      # paquets a compiler, figes a un commit
    vus.update(n.lower() for n, _, _ in L)
    for dossier in dict.fromkeys([moteurs.installation(m)[0], d]):
        for f in sorted(dossier.glob('requirements*.txt')) if dossier.is_dir() else []:
            for l in f.read_text(encoding='utf-8', errors='replace').splitlines():
                l = l.split(' #')[0].strip()
                if not l or l.startswith('#'): continue
                x = PAQUET.fullmatch(l)
                if not x: main.append(f'{f.name} : {l}')
                elif x[1].lower() not in vus: vus.add(x[1].lower()); L.append((x[1], l, f.name))
    return L, main


def installees(py, noms):
    if not py.is_file() or not noms: return {}
    try: return json.loads(subprocess.run([str(py), '-I', '-c', VERSIONS, *noms], capture_output=True, text=True, timeout=120).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired): return {}


def commit_de(d):
    if not (d / '.git').exists(): return None
    r = subprocess.run(['git', '-C', str(d), '-c', 'safe.directory=*', 'rev-parse', 'HEAD'], capture_output=True, text=True, timeout=30)
    return r.stdout.strip() or None


def dependances(m):
    """[{cle, nom, etat, action}] ; action : « Installer », « Mettre à jour », « Réinstaller » (élément géré par l'atelier) ou None"""
    if m == 'sharp_natif':
        L = moteurs.manque(m)
        return [{'cle': 'main', 'nom': x, 'etat': 'à configurer dans le worker Atelier', 'action': None} for x in L] or [{'cle': 'main', 'nom': 'Worker et poids SHARP locaux', 'etat': 'présents', 'action': None}]
    nom, commit, _, d, py = dossiers(m); L = []
    ajoute = lambda cle, n, etat, action=None: L.append({'cle': cle, 'nom': n, 'etat': etat, 'action': action})
    if not d.is_dir() or not any(d.iterdir()): ajoute('depot', f'Dépôt {nom}', 'absent', 'Installer')
    else:
        c = commit_de(d)
        if c == commit: ajoute('depot', f'Dépôt {nom}', f'à la version attendue ({commit[:7]})', 'Réinstaller' if (d / '.git' / MARQUE).is_file() else None)
        elif (d / '.git' / MARQUE).is_file(): ajoute('depot', f'Dépôt {nom}', f'version {str(c)[:7]}, attendue {commit[:7]}', 'Mettre à jour')
        else: ajoute('depot', f'Dépôt {nom}', f'installé à la main ({str(c)[:7] if c else "sans git"}), non modifié')
    if m in SANS_ENV: return prerequis(m) + L + poids_de(m)
    geree = (py.parent.parent / MARQUE).is_file()
    if py.is_file(): ajoute('env', 'Environnement Python', 'présent' if geree else 'existant, non modifié', 'Réinstaller' if geree else None)
    else: ajoute('env', 'Environnement Python', 'absent', 'Installer')
    P, main = requis(m); V = installees(py, [n for n, _, _ in P])
    for n, ligne, f in P:
        v = V.get(n); epingle = re.search(r'(?<![<>!~=])==\s*([^,;\s*]+)\s*(;|$)', ligne)
        if not v: etat, action = 'absent', 'Installer'
        elif epingle and v.split('+')[0] != epingle[1].split('+')[0]: etat, action = f'version {v}, demandée {epingle[1]}', 'Mettre à jour'
        else: etat, action = f'installé ({v})', 'Réinstaller'
        if action != 'Réinstaller' and not epingle and ' @ git+' not in ligne: etat += ', version non fixée par le dépôt'
        ajoute(f'paquet:{n}', ligne, etat, action if geree else None)
    for x in main: ajoute('main', x, 'à faire à la main')
    if py.is_file() and P:
        try:
            r = subprocess.run([str(py), '-I', '-m', 'pip', 'check'], capture_output=True, text=True, timeout=180)
            vu = (r.stdout or r.stderr).strip()[-600:] if r.returncode else 'aucun'
        except (OSError, subprocess.TimeoutExpired) as e: vu = f'non vérifiés ({type(e).__name__})'
        ajoute('conflits', 'Conflits entre paquets (pip check)', vu)
    return prerequis(m) + L + telechargements(m, d) + poids_de(m)


def telechargements(m, d):
    """les poids connus : absents, incomplets (taille) ou présents. Rien avant que le dépôt soit là."""
    if not d.is_dir() or not any(d.iterdir()): return []
    geree = (d / '.git' / MARQUE).is_file(); L = []
    for url, rel, taille, archive, note in TELECHARGE.get(m, []):
        p = d / rel; nom = f'{p.name} ({taille / 1e6:.0f} Mo)' + (f', {note}' if note else '')
        if archive and (d / '.git' / f'{MARQUE}-{p.name}').is_file(): etat, action = 'extrait', 'Réinstaller'
        elif archive: etat, action = 'non extrait par l’atelier', 'Installer' if geree else None      # extraire écraserait une installation à la main
        elif not p.is_file(): etat, action = 'absent', 'Installer'
        elif p.stat().st_size != taille: etat, action = f'taille inattendue ({p.stat().st_size} octets)', 'Mettre à jour' if geree else None
        else: etat, action = 'présent', 'Réinstaller' if geree else None
        L.append({'cle': f'web:{p.name}', 'nom': nom, 'etat': etat, 'action': action})
    return L


def poids_de(m):
    return [{'cle': 'poids', 'nom': x['fichier'], 'etat': 'poids présents' if x['present'] else 'poids absents, à télécharger selon le dépôt', 'action': None}
            for x in (moteurs.poids(m, moteurs.valeurs(m)) if m in moteurs.MOTEURS else [])]


def manquants(D):
    return [x for x in D if x['action'] in ('Installer', 'Mettre à jour') and not x['cle'].startswith('outil:')]      # outils du poste : un par un


def pip_recent(py):
    """le pip livre avec Python 3.10 ignore les certificats de Windows : il echoue derriere un antivirus qui controle le trafic. uv, s'il est la, sait les lire"""
    return ['uv', 'pip', 'install', '--python', str(py), '--upgrade', 'pip'] if shutil.which('uv') else [str(py), '-m', 'pip', 'install', '--upgrade', 'pip']


def etapes(m, cle):
    """commandes d'un élément ; refuse tout ce qui n'est pas installable ou mettable à jour"""
    nom, commit, sous, d, py = dossiers(m)
    if cle.startswith('outil:'):
        o = cle[6:]
        if not any(x['cle'] == cle and x['action'] for x in prerequis(m)): raise ValueError('outil déjà présent, ou à installer à la main')
        v = BESOINS.get(m, {}).get(o) if o == 'cuda' else ''
        return [['winget', 'install', '-e', '--id', WINGET[o], *(['--version', v] if v else []), '--accept-package-agreements', '--accept-source-agreements']]
    D = dependances(m)
    if cle == 'paquets':                     # ce qui manque, sinon tout réinstaller
        Q = [x for x in D if x['cle'].startswith('paquet:')]; cles = [x['cle'] for x in (manquants(Q) or [x for x in Q if x['action']])]
    else: cles = [x['cle'] for x in D if x['cle'] == cle and x['action']]
    if not cles: raise ValueError('rien à faire pour cet élément : absent de la liste, ou installation faite à la main')
    action = next((x['action'] for x in D if x['cle'] == cles[0]), None); refaire = action == 'Réinstaller'
    if cle == 'depot':
        neuf = not d.is_dir() or not any(d.iterdir())
        C = [['git', 'clone', '--no-checkout', f'https://github.com/{nom}.git', str(d)]] if neuf else [['git', '-C', str(d), 'fetch', 'origin']]
        C.append(['git', '-C', str(d), 'checkout', *(['--force'] if refaire else []), '--detach', commit])      # --force : fichiers suivis remis à neuf
        if sous: C.append(['git', '-C', str(d), 'submodule', 'update', '--init', '--recursive'])
        return C
    if cle.startswith('web:'):
        return [('web', url, d / rel, taille, archive, note) for url, rel, taille, archive, note in TELECHARGE[m] if f'web:{Path(rel).name}' in cles]
    if cle == 'env':
        v = py.parent.parent
        if v.exists() and any(v.iterdir()) and not (v / MARQUE).is_file() and not refaire: raise ValueError(f'{v.as_posix()} existe mais ne contient pas {py.name} : à vérifier à la main')
        veut = RECETTES.get(m, {}).get('python'); choisi = os.environ.get('TETE_PYTHON_BASE')
        base = [choisi] if choisi else (python_de(veut) or ['py', f'-{veut}']) if veut else [sys.executable]
        return [[*base, '-m', 'venv', *(['--clear'] if refaire else []), str(v)], pip_recent(py)]
    R = RECETTES.get(m, {}); torch, cuda = R.get('torch', ([], '')); index = {PAQUET.fullmatch(l)[1] for l in torch}; G = {}
    for n, ligne, _ in requis(m)[0]:                     # un appel pip par jeu d'options, torch d'abord
        if f'paquet:{n}' not in cles: continue
        o = ['--index-url', TORCH + cuda] if n in index else ['--no-deps'] if n in R.get('sans_deps', []) else []
        if ' @ git+' in ligne: o = ['--no-build-isolation']      # leur setup.py a besoin du torch deja installe
        G.setdefault(tuple(o), []).append(ligne)
    force = ['--force-reinstall', '--no-deps'] if refaire else []
    return [[str(py), '-m', 'pip', 'install', *dict.fromkeys([*force, *o]), *lignes] for o, lignes in G.items()]


def commandes_prevues(m, cle):
    """ce que la page montre avant de confirmer"""
    if cle != 'tout': return [ecrit(c) for c in etapes(m, cle)]
    D = dependances(m); R = [x['cle'] for x in manquants(D) if x['cle'] in ('depot', 'env')]
    L = [ecrit(c) for k in R for c in etapes(m, k)]
    L += [ecrit(c) for x in manquants(D) if x['cle'].startswith('web:') for c in etapes(m, x['cle'])]
    if m not in SANS_ENV:
        if any(x['cle'].startswith('paquet:') and x['action'] for x in D) and not R: L += commandes_prevues(m, 'paquets')
        elif R: L.append('puis les paquets du dépôt, s’il en liste')
    if 'depot' in R and m in TELECHARGE: L.append(f'puis {sum(t for _, _, t, _, _ in TELECHARGE[m]) / 1e9:.1f} Go de poids depuis huggingface.co' + ''.join(f' ; {n}' for *_, n in TELECHARGE[m] if n))
    if not L: raise ValueError('rien à installer ni à réinstaller : installation faite à la main, ou dépôt sans requirements*.txt')
    return L


def ecrit(c):
    if c[0] != 'web': return subprocess.list2cmdline(c)
    _, url, p, taille, archive, note = c
    return f'télécharger {url} ({taille / 1e6:.0f} Mo) vers {p.as_posix()}' + (' puis extraire' if archive else '') + (f' ; {note}' if note else '')


def telecharge(c, d, ouvre=urllib.request.urlopen):
    """écrit à côté puis renomme ; la taille doit être celle relevée"""
    _, url, p, taille, archive, _note = c; p.parent.mkdir(parents=True, exist_ok=True); part = p.with_name(p.name + '.part')
    with ouvre(url) as r, part.open('wb') as f:
        fait = 0
        while bloc := r.read(1 << 22):
            f.write(bloc); fait += len(bloc)
            if fait % (1 << 27) < (1 << 22): print(f'  {p.name} : {fait / 1e6:.0f} / {taille / 1e6:.0f} Mo', flush=True)
    if part.stat().st_size != taille: sys.exit(f'{p.name} : {part.stat().st_size} octets reçus, {taille} attendus (fichier changé ou coupure)')
    os.replace(part, p)
    if archive:
        dest = p.parent if p.parent.name == 'demos' else d
        with tarfile.open(p) as t:
            try: t.extractall(dest, filter='data')            # refuse les chemins hors du dossier
            except TypeError: sys.exit('Python trop ancien pour extraire sans risque (3.10.12 au moins)')
        p.unlink()
        if (d / '.git').is_dir(): (d / '.git' / f'{MARQUE}-{p.name}').write_text('', encoding='utf-8')


def tout(m, simuler=False, lance=subprocess.run):
    """dépôt et environnement s'ils manquent, puis les paquets (qui ne sont connus qu'une fois le dépôt là)"""
    if simuler: print('\n'.join(commandes_prevues(m, 'tout'))); return
    for k in ('depot', 'env'):
        if any(x['cle'] == k for x in manquants(dependances(m))): installe(m, k, lance=lance)
    if any(x['cle'].startswith('paquet:') and x['action'] for x in dependances(m)): installe(m, 'paquets', lance=lance)
    for x in manquants(dependances(m)):
        if x['cle'].startswith('web:'): installe(m, x['cle'], lance=lance)


def supprime(p):
    """dossier ou fichier à nous ; git laisse des fichiers en lecture seule sous Windows"""
    def force(f, chemin, _): os.chmod(chemin, stat.S_IWRITE); f(chemin)
    if p.is_dir() and not p.is_symlink(): shutil.rmtree(p, onerror=force)
    else: p.unlink(missing_ok=True)


def installe(m, cle, simuler=False, lance=subprocess.run):
    if cle == 'tout': return tout(m, simuler, lance)
    C = etapes(m, cle); _, _, _, d, py = dossiers(m); neuf = cle == 'depot' and C[0][1] == 'clone'
    tmp = d.with_name(d.name + '.atelier-tmp')            # cloné à côté puis renommé : une coupure ne laisse pas un dossier « à la main »
    for argv in C:
        print('> ' + ecrit(argv), flush=True)
        if simuler: continue
        if argv[0] == 'web': telecharge(argv, d); continue
        if neuf and argv[1] == 'clone': supprime(tmp); argv = [*argv[:-1], str(tmp)]
        if cle == 'env':                                  # la marque est posée avant : une coupure reste réparable
            v = py.parent.parent; v.mkdir(parents=True, exist_ok=True)
            if '--clear' in argv:
                for x in v.iterdir():
                    if x.name != MARQUE: supprime(x)
                argv = [a for a in argv if a != '--clear']
            (v / MARQUE).write_text('', encoding='utf-8')
        r = lance(argv, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'UV_SYSTEM_CERTS': '1'})
        if r.returncode: sys.exit(f'échec (code {r.returncode})')
        if neuf and argv[1] == 'clone':
            (tmp / '.git' / MARQUE).write_text('', encoding='utf-8')
            if d.is_dir(): d.rmdir()                      # vide, sinon le dépôt n'aurait pas été à installer
            d.parent.mkdir(parents=True, exist_ok=True); os.replace(tmp, d)
        if cle == 'env' and not py.is_file(): print(f'Attention : Python attendu en {py.as_posix()}, à indiquer dans « Installation ».')
    if not simuler: print('fini')


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '--simuler']
    if len(a) != 2: sys.exit(__doc__)
    try: installe(a[0], a[1], '--simuler' in sys.argv)
    except ValueError as e: sys.exit(str(e))

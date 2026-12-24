"""Dépendances d'un moteur externe : dépôt à un commit fixé, environnement Python isolé, paquets de ses requirements*.txt.
usage : installe.py <moteur> <tout|depot|env|paquets|paquet:NOM> [--simuler]
Chaque élément s'installe, se met à jour ou se réinstalle séparément ; « tout » installe ce qui manque, et
réinstalle les paquets s'il ne manque rien. Seuls le dépôt et l'environnement créés ici sont modifiés : une
installation faite à la main (ex. FaceAnything, RealDenseFace) est lue, jamais touchée. Les poids ne sont pas téléchargés.
Aucune recette n'a été essayée sur GPU : certains dépôts demandent des étapes que leur requirements.txt ne dit pas."""
import json, os, re, subprocess, sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent)); import chemins, moteurs

# moteur : (dépôt GitHub, commit relevé le 24 décembre 2026, sous-modules). Orbite H3 et Multi-vues : scripts de ce dépôt.
DEPOTS = {
    'uika': ('ant-research/UIKA', 'c539f41df842ff21faba49cd60e65e73774e8fbd', False),
    'facelift': ('weijielyu/FaceLift', '0a9420c1480db1e22daa6dee192b76a013295992', False),
    'cap4d': ('felixtaubner/cap4d', '1f25e99702ab5c0b38aa5e195fdd6cd963fa528c', False),
    'faceanything': ('kocasariumut/FaceAnything', '2fb31d11cfa0d750e53c2acaf2c2fda469704ee7', False),
    'uvfacefusion': ('grignarder/UVFaceFusion', 'f2b55d6f85393fe9a562fba89418c93b4dce9f5b', False),
    'realdense': ('LinzhouLi/RealDenseFace', 'a95f913d5a4ecd6057e4f50842398554cce2656e', False),
    'up2you': ('zcai0612/UP2You', '626ed9fb63edc095ad63336c4e8887d83069c9ab', False),
    'etchx': ('XiaobenLi00/ETCH-X', '3765f6f6e5bd9c8688598e323d3972714f6403ee', False),
    'vggtface': ('grignarder/vggtface', 'ef3c7119bbf22acfed7ea9407107d09ea94668fa', False),
    'lam': ('aigc3d/LAM', '339573649dd93df4cba8093a964e85a80d1b61f3', False),
    'iga': ('RaymondJiangkw/InstantGaussianAvatar', 'be107e579f0434cc7f88f9abbaeab36ba99a2cb6', False),
    'gagavatar': ('xg-chu/GAGAvatar', '8aa3ddfcd4416aa2434a0ef4c533fd2a6570bbb6', True),
    'safehair': ('SAFE-Hair/Code', '6d0bada7f0a3f9011337b60675db60b3df7c990c', False),
    'lhmpp': ('aigc3d/LHM-plusplus', '906b5d9fb967ab42efb92f6fa55bf22cac86b653', True),
    'pshuman': ('pengHTYX/PSHuman', 'f2a635126dca3bf0526b4a08723cb84a79b57cab', False),
    'gtavatar': ('KelianB/GTAvatar', '0e30359a56f5db7c4c93b125febc2bbf02c329e4', True),
    'persona': ('mks0601/PERSONA_RELEASE', '0461b6749950f8966c0e5be4085e90c9fc199a30', False),
    'disco4d': ('disco-4d/Disco4D', '8355f14154a66ed888d46fb4d03966e1c34a715e', False),
    'spark': ('KelianB/SPARK', '715fd308bf4b9b5ee365841a7439f0c58b966a11', True),
    'sipp': ('biomac-group/sipp2', 'c337cd8506b62c47afc304be1510f332f111e169', False),
    'artifixer': ('nv-tlabs/ArtiFixer', '753543c2b39090c54517b8ed59f7f7c72fffbd6d', True),
}
SANS_ENV = {'sipp', 'artifixer'}          # SIPP tourne sous Docker ; ArtiFixer est lancé par le python du worker


MARQUE = 'atelier-installe'              # posée dans .git/ et dans l'environnement : ce que l'atelier a le droit de modifier
# une ligne simple « nom[extra] spécification » ; options, URL et chemins restent à installer à la main
PAQUET = re.compile(r'([A-Za-z0-9][A-Za-z0-9._-]*)(\[[A-Za-z0-9._,-]+\])?\s*((?:[<>=!~]=?\s*[A-Za-z0-9.*+!_-]+\s*,?\s*)*)(;[^#]*)?')
VERSIONS = ('import json,sys\nfrom importlib import metadata\nr={}\nfor n in sys.argv[1:]:\n try: r[n]=metadata.version(n)\n'
            ' except Exception: r[n]=None\nprint(json.dumps(r))')


def dossiers(m):
    """(nom du dépôt, commit, sous-modules, dossier du clone, python du moteur)"""
    if m not in DEPOTS: raise ValueError('ce moteur n’a pas de dépôt à installer')
    d, py = moteurs.installation(m)
    if m == 'sipp': d = Path(chemins.RAC) / 'sipp2'
    elif m == 'safehair' and d.name == 'SAFE-Hair': d = d.parent          # le dépôt contient le sous-dossier SAFE-Hair/
    return (*DEPOTS[m], d, py)


def requis(m):
    """(paquets simples des requirements*.txt [(nom, ligne, fichier)], lignes à installer à la main)"""
    d, _ = dossiers(m)[3:]; L, main, vus = [], [], set()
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
    nom, commit, _, d, py = dossiers(m); L = []
    ajoute = lambda cle, n, etat, action=None: L.append({'cle': cle, 'nom': n, 'etat': etat, 'action': action})
    if not d.is_dir() or not any(d.iterdir()): ajoute('depot', f'Dépôt {nom}', 'absent', 'Installer')
    else:
        c = commit_de(d)
        if c == commit: ajoute('depot', f'Dépôt {nom}', f'à la version attendue ({commit[:7]})', 'Réinstaller' if (d / '.git' / MARQUE).is_file() else None)
        elif (d / '.git' / MARQUE).is_file(): ajoute('depot', f'Dépôt {nom}', f'version {str(c)[:7]}, attendue {commit[:7]}', 'Mettre à jour')
        else: ajoute('depot', f'Dépôt {nom}', f'installé à la main ({str(c)[:7] if c else "sans git"}), non modifié')
    if m in SANS_ENV: return L + poids_de(m)
    geree = (py.parent.parent / MARQUE).is_file()
    if py.is_file(): ajoute('env', 'Environnement Python', 'présent' if geree else 'existant, non modifié', 'Réinstaller' if geree else None)
    else: ajoute('env', 'Environnement Python', 'absent', 'Installer')
    P, main = requis(m); V = installees(py, [n for n, _, _ in P])
    for n, ligne, f in P:
        v = V.get(n); epingle = re.search(r'(?<![<>!~=])==\s*([^,;\s*]+)\s*(;|$)', ligne)
        if not v: etat, action = 'absent', 'Installer'
        elif epingle and v.split('+')[0] != epingle[1].split('+')[0]: etat, action = f'version {v}, demandée {epingle[1]}', 'Mettre à jour'
        else: etat, action = f'installé ({v})', 'Réinstaller'
        if action != 'Réinstaller' and not epingle: etat += ', version non fixée par le dépôt'
        ajoute(f'paquet:{n}', ligne, etat, action if geree else None)
    for x in main: ajoute('main', x, 'à installer à la main')
    if py.is_file() and P:
        try:
            r = subprocess.run([str(py), '-I', '-m', 'pip', 'check'], capture_output=True, text=True, timeout=180)
            vu = (r.stdout or r.stderr).strip()[-600:] if r.returncode else 'aucun'
        except (OSError, subprocess.TimeoutExpired) as e: vu = f'non vérifiés ({type(e).__name__})'
        ajoute('conflits', 'Conflits entre paquets (pip check)', vu)
    return L + poids_de(m)


def poids_de(m):
    return [{'cle': 'poids', 'nom': x['fichier'], 'etat': 'poids présents' if x['present'] else 'poids absents, à télécharger selon le dépôt', 'action': None}
            for x in (moteurs.poids(m, moteurs.valeurs(m)) if m in moteurs.MOTEURS else [])]


def manquants(D):
    return [x for x in D if x['action'] in ('Installer', 'Mettre à jour')]


def etapes(m, cle):
    """commandes d'un élément ; refuse tout ce qui n'est pas installable ou mettable à jour"""
    nom, commit, sous, d, py = dossiers(m); D = dependances(m)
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
    if cle == 'env':
        v = py.parent.parent
        if v.exists() and not refaire: raise ValueError(f'{v.as_posix()} existe mais ne contient pas {py.name} : à vérifier à la main')
        return [[os.environ.get('TETE_PYTHON_BASE', sys.executable), '-m', 'venv', *(['--clear'] if refaire else []), str(v)]]
    lignes = {f'paquet:{n}': l for n, l, _ in requis(m)[0]}
    return [[str(py), '-m', 'pip', 'install', *(['--force-reinstall', '--no-deps'] if refaire else []), *(lignes[c] for c in cles)]]


def commandes_prevues(m, cle):
    """ce que la page montre avant de confirmer"""
    if cle != 'tout': return [subprocess.list2cmdline(c) for c in etapes(m, cle)]
    D = dependances(m); R = [x['cle'] for x in manquants(D) if x['cle'] in ('depot', 'env')]
    L = [subprocess.list2cmdline(c) for k in R for c in etapes(m, k)]
    if m not in SANS_ENV:
        if any(x['cle'].startswith('paquet:') and x['action'] for x in D) and not R: L += commandes_prevues(m, 'paquets')
        elif R: L.append('puis les paquets des requirements*.txt du dépôt')
    if not L: raise ValueError('rien à installer ni à réinstaller : installation faite à la main, ou dépôt sans requirements*.txt')
    return L


def tout(m, simuler=False, lance=subprocess.run):
    """dépôt et environnement s'ils manquent, puis les paquets (qui ne sont connus qu'une fois le dépôt là)"""
    if simuler: print('\n'.join(commandes_prevues(m, 'tout'))); return
    for k in ('depot', 'env'):
        if any(x['cle'] == k for x in manquants(dependances(m))): installe(m, k, lance=lance)
    if any(x['cle'].startswith('paquet:') and x['action'] for x in dependances(m)): installe(m, 'paquets', lance=lance)


def installe(m, cle, simuler=False, lance=subprocess.run):
    if cle == 'tout': return tout(m, simuler, lance)
    C = etapes(m, cle); _, _, _, d, py = dossiers(m); neuf = cle == 'depot' and C[0][1] == 'clone'
    for argv in C:
        print('> ' + subprocess.list2cmdline(argv), flush=True)
        if simuler: continue
        r = lance(argv, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
        if r.returncode: sys.exit(f'échec (code {r.returncode})')
        if neuf and argv[1] == 'clone': (d / '.git' / MARQUE).write_text('', encoding='utf-8')
        if cle == 'env':
            (py.parent.parent / MARQUE).write_text('', encoding='utf-8')
            if not py.is_file(): print(f'Attention : Python attendu en {py.as_posix()}, à indiquer dans « Installation ».')
    if not simuler: print('fini')


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '--simuler']
    if len(a) != 2: sys.exit(__doc__)
    try: installe(a[0], a[1], '--simuler' in sys.argv)
    except ValueError as e: sys.exit(str(e))

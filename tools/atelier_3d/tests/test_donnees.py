"""Fichiers tires des modeles : retrouves apres une mise a jour, jamais remplaces en silence. Et un import local ne doit pas masquer celui du module."""
import ast, os, subprocess, sys
from pathlib import Path

TETE = Path(__file__).resolve().parents[1] / 'tete'
ABSENTS = ('gnm_udim.npz', 'gnm_mp.npz', 'gnm_flame_corr.npz', 'flame_regions.npz', 'mhr_lod1_uv.npz', 'mhr_lod1_faces.npy', 'cartes.npz', 'grain_peau.png', 'grain_couleur.png', 'teint_yeux.png', 'eau.png')


def donnee(nom, **env):
    code = "import sys; sys.path.append(sys.argv[1]); import chemins; print(chemins.donnee(sys.argv[2]).as_posix())"
    e = {k: v for k, v in os.environ.items() if k != 'TETE_DONNEES'}; e.update(env)
    return subprocess.run([sys.executable, '-I', '-X', 'utf8', '-c', code, str(TETE), nom], env=e, capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()


def test_dossier_commun_aux_versions(tmp_path):
    d = tmp_path / 'Face3D' / 'tete'; d.mkdir(parents=True)
    assert donnee('absent_essai.npz', ATELIER_RACINE=str(tmp_path)) == (d / 'absent_essai.npz').as_posix()
    autre = tmp_path / 'autre'; autre.mkdir()
    assert donnee('absent_essai.npz', ATELIER_RACINE=str(tmp_path), TETE_DONNEES=str(autre)) == (autre / 'absent_essai.npz').as_posix()


def test_a_cote_du_code_d_abord_et_sans_dossier_commun(tmp_path):
    (tmp_path / 'Face3D' / 'tete').mkdir(parents=True)
    assert donnee('config.json', ATELIER_RACINE=str(tmp_path)) == (TETE / 'config.json').as_posix()
    assert donnee('absent_essai.npz', ATELIER_RACINE=str(tmp_path / 'vide')) == (TETE / 'absent_essai.npz').as_posix()


def test_lectures_par_donnee():
    """un de ces fichiers cherche directement a cote du code disparait a la version suivante"""
    for p in [*TETE.glob('*.py'), *TETE.parent.glob('scripts/*.py')]:
        for i, l in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            for f in ABSENTS:
                assert not (f"T / '{f}'" in l or f"with_name('{f}')" in l or f"parent / '{f}'" in l or f"parent / 'iris_refs/{f}'" in l or f"/tete/{f}" in l), f'{p.name}:{i} : utiliser chemins.donnee'


def test_import_local_ne_masque_pas_le_module():
    """`import shutil` au fond d'une branche rend `shutil` local a toute la fonction : UnboundLocalError ailleurs"""
    fautes = []
    for p in [*TETE.glob('*.py'), *TETE.parent.glob('scripts/*.py')]:
        arbre = ast.parse(p.read_text(encoding='utf-8'))
        noms = lambda n: {(a.asname or a.name).split('.')[0] for a in n.names}
        haut = set().union(*[noms(n) for n in arbre.body if isinstance(n, (ast.Import, ast.ImportFrom))])
        for f in ast.walk(arbre):
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
            for bloc in ast.walk(f):
                for champ in ('body', 'orelse', 'finalbody'):
                    corps = getattr(bloc, champ, None)
                    if not isinstance(corps, list): continue
                    for n in corps:
                        if isinstance(n, (ast.Import, ast.ImportFrom)) and noms(n) & haut:
                            dedans = {id(x) for c in corps for x in ast.walk(c)}
                            fautes += [f'{p.name}:{x.lineno} {x.id}' for x in ast.walk(f) if isinstance(x, ast.Name) and x.id in noms(n) & haut and (id(x) not in dedans or x.lineno < n.lineno)]
    assert not fautes, fautes


def valeur(code, racine, **env):
    e = {k: v for k, v in os.environ.items() if k not in ('TETE_PHOTOS', 'TETE_SORTIE')}; e.update(env, ATELIER_RACINE=str(racine))
    return subprocess.run([sys.executable, '-I', '-X', 'utf8', '-c', "import sys; sys.path.append(sys.argv[1]); " + code, str(TETE)], env=e, capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()


def test_photos_communes_aux_versions(tmp_path):
    lit = 'import chemins; print(chemins.PHOTOS)'
    assert Path(valeur(lit, tmp_path)) == TETE.parent / 'ui_photos'
    (tmp_path / 'Face3D').mkdir()
    assert Path(valeur(lit, tmp_path)) == tmp_path / 'Face3D/ui_photos'
    assert Path(valeur(lit, tmp_path, TETE_PHOTOS=str(tmp_path / 'p'))) == tmp_path / 'p'


def test_photo_retrouvee_apres_rangement(tmp_path):
    """photo copiee dans le dossier commun, ancienne version effacee : retrouvee si taille et date sont les memes, refusee sinon"""
    import pickle, zipfile
    z = tmp_path / 'FLAME/zips'; z.mkdir(parents=True)
    with zipfile.ZipFile(z / 'FLAME_masks.zip', 'w') as f: f.writestr('m.pkl', pickle.dumps({}))
    d = tmp_path / 'Face3D/ui_photos/essai'; d.mkdir(parents=True); (d / 'source.bin').write_bytes(b'abc')
    code = """
import hashlib, os; from pathlib import Path; import studio_serveur as S
c = Path(S._ch.PHOTOS) / 'essai/source.bin'; st = c.stat(); vieux = 'V:/ancienne/source.bin'
cle = 'p' + hashlib.sha1(f'{vieux}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()[:8]; rg = {'vues': {cle: vieux}, 'photos': ['source.bin']}
print(S.chemin_photo(rg, cle, 'essai') == c); c.write_bytes(b'autre photo'); print(S.chemin_photo(rg, cle, 'essai'))"""
    assert valeur(code.strip().replace(chr(10), '; '), tmp_path).split() == ['True', 'None']

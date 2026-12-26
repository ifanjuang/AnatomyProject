"""Le code partage doit se lire, garder ses chemins dans chemins.py et ne contenir ni photo de personne ni donnee de modele."""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
PY = sorted([*RACINE.glob('tete/*.py'), *RACINE.glob('scripts/*.py')])


def test_tout_se_lit():
    assert len(PY) > 90
    for p in PY: ast.parse(p.read_text(encoding='utf-8'), p.name)
    json.loads((RACINE / 'tete/config.json').read_text(encoding='utf-8'))


def test_pas_de_chemin_du_poste():
    # seuls restent les emplacements standard de Windows, remplacables par variable
    ok = re.compile(r'C:[/\\]+Program Files')
    for p in [*PY, *RACINE.glob('tete/*.js'), *RACINE.glob('tete/*.html'), *RACINE.glob('tete/*.sh'), RACINE / 'tete/config.json']:
        for m in re.finditer(r'\b[A-Z]:[/\\]+[A-Za-z]', p.read_text(encoding='utf-8')):
            assert ok.match(p.read_text(encoding='utf-8'), m.start()), f'{p.name} : {m.group()}'


def test_racine_reglable():
    code = "import sys; sys.path.append(sys.argv[1]); import chemins; print(chemins.RAC, chemins.WORKER, chemins.SORTIE)"
    env = dict(os.environ, ATELIER_RACINE='/outils'); [env.pop(k, None) for k in ('TETE_WORKER_PYTHON', 'TETE_SORTIE')]
    r = subprocess.run([sys.executable, '-I', '-c', code, str(RACINE / 'tete')], env=env, capture_output=True, text=True, check=True).stdout.split()
    assert r[0] == '/outils' and all(x.startswith('/outils/') for x in r[1:])


def test_images_suivies():
    r = subprocess.run(['git', 'ls-files', '.'], cwd=RACINE, capture_output=True, text=True)
    if r.returncode: return
    lourds = [f for f in r.stdout.split() if Path(f).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp', '.npz', '.npy', '.glb', '.mp4')]
    assert all(re.fullmatch(r'tete/(iris_refs/[0-7]\.jpg|corps_zones\.npz)', f) for f in lourds), lourds


def test_scripts_locaux_presents():
    """un script appele par son chemin (`T / 'x.py'`, `S / 'x.py'`) doit exister ici"""
    ici = {p.name for p in PY}
    for p in PY:
        for m in re.finditer(r"\b[TS] / '([a-z0-9_]+\.py)'", p.read_text(encoding='utf-8')):
            assert m.group(1) in ici, f'{p.name} appelle {m.group(1)}'


def test_noms_locaux_importables():
    """tout module importe sans etre installe ni standard doit etre un fichier du depot ou un outil externe connu"""
    ici = {p.stem for p in PY} | {p.stem for p in RACINE.parents[1].glob('generation/sharp2/*.py')}
    assert {'chemins', 'cheveux_3d', 'corps_3d', 'observed_uv_bake', 'mhr_evidence', 'camera_contract'} <= ici


def test_curseurs_par_zone(tmp_path):
    """bornes des curseurs, et ordre menton / levres lu dans les copies"""
    np = __import__('pytest').importorskip('numpy'); __import__('pytest').importorskip('scipy')
    sys.path.insert(0, str(RACINE / 'tete'))
    try: import zones
    finally: sys.path.pop(0)
    assert zones.borne('zone nez', -9) == -1 and zones.borne('zone nez', 9) == .5 and zones.borne('zone yeux', -9) == -.5
    assert zones.borne('correction Sapiens2', -1) == 0 and zones.borne('sourire', 9) == 1
    for e in ('contour', 'menton', 'levres'): np.savez(tmp_path / f'cam_tete_repos_avant_{e}.npz', Xc=np.zeros((2, 3)), **({'menton': 0.} if e == 'levres' else {}))
    assert [e for e, _ in zones.etapes(tmp_path)] == ['contour', 'menton', 'levres']
    np.savez(tmp_path / 'cam_tete_repos_avant_levres.npz', Xc=np.zeros((2, 3)))
    assert [e for e, _ in zones.etapes(tmp_path)] == ['contour', 'levres', 'menton']


def test_sapiens2_en_5b():
    """un seul fichier choisit les modeles ; tout en 5B sauf le detourage, qui n'existe pas en 5B"""
    sys.path.insert(0, str(RACINE / 'tete'))
    try: import sapiens2_modeles as m
    finally: sys.path.pop(0)
    assert {k for k, v in m.MODELES.items() if not v[0].endswith('-5b')} == {'detourage'}
    assert all(k in m.SIGNATURE for k in m.MODELES)
    assert 'float32' in m.SIGNATURE          # tetes en bf16 : profondeur en marches de 2 a 4 mm
    ailleurs = [p.name for p in (RACINE / 'tete').glob('*.py') if p.name != 'sapiens2_modeles.py' and 'facebook/sapiens2-' in p.read_text(encoding='utf-8')]
    assert not ailleurs, ailleurs


def test_avatar_photo_reste_une_option():
    lit = lambda f: (RACINE / 'tete' / f).read_text(encoding='utf-8')
    assert json.loads(lit('config.json'))['avatar_photo'] is False
    assert "'avatar_photo'" in lit('atelier.py') and "'avatar_photo.splat'" in lit('studio_serveur.py')
    # une tete refaite sans l'option ne garde pas l'avatar de l'ancienne
    assert "(R / 'splats' / 'avatar_photo.ply').unlink" in lit('tete.py')
    # couleurs bornees et dessin en 16 bits, sinon la peau vire au rose et au vert
    assert '.clamp(0, 1)' in lit('avatar_detail.py') and 'THREE.HalfFloatType' in lit('studio.html')


def _outil(nom):
    import importlib
    sys.path.insert(0, str(RACINE / 'tete'))
    try: return importlib.import_module(nom)
    finally: sys.path.pop(0)


def test_zones_de_forme_et_fondu():
    formes, zones = _outil('formes'), _outil('zones')

    noms = set(formes.ZONES)
    assert noms == {'crane', 'front', 'yeux', 'nez', 'pommettes', 'joues', 'levres', 'machoire', 'menton'}
    assert set(zones.NOMS) == noms - {'crane'}      # aucune etape ne corrige le crane
    assert set(formes.BAS) == {'pommettes', 'joues', 'machoire', 'menton'}
    # un melange se dose de 0 a 1, une correction de -1 a 0,5
    assert zones.borne('mix p3d nez', 9) == 1 and zones.borne('mix p3d nez', -1) == 0


def test_choix_de_splats(tmp_path):
    s = _outil('splats_choix')
    assert s.options('avatar', {'detail': False, 'inconnu': True}) == {'detail': False, 'agrandir': True, 'resolution': '2048', 'pas': 300}
    (tmp_path / 'splats').mkdir(); (tmp_path / 'studio').mkdir()
    for f in ('tete_match.ply', 'autre.ply'): (tmp_path / 'splats' / f).write_bytes(b'x')
    (tmp_path / 'splats/choix.json').write_text('{"match": {"miroir": true}}')
    s.effacer(tmp_path)                       # une tete refaite perd les splats faits a la demande, et rien d'autre
    assert [p.name for p in (tmp_path / 'splats').iterdir()] == ['autre.ply']


def test_calques_refuse_ce_qui_n_est_pas_prevu(tmp_path):
    import base64, io, pytest; t = _outil('textures_choix')
    from PIL import Image
    def png(n):
        b = io.BytesIO(); Image.new('RGB', (n, n), (9, 8, 7)).save(b, 'PNG'); return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
    c = dict(src='photo', mode='detail', op=300, vu=1, masque=png(8)); j = lambda **k: {'image': png(16), 'etat': {'detail': 6, 'calques': [{**c, **k}]}}
    for k in ({'src': '../x'}, {'mode': 'x'}, {'masque': 'x'}):
        with pytest.raises(ValueError): t.garder_calques(tmp_path, j(**k))
    assert not (tmp_path / 'textures').exists() or not list((tmp_path / 'textures').rglob('*.png'))
    t.garder_calques(tmp_path, j()); e = t.lire_calques(tmp_path)
    assert e['calques'][0]['op'] == 100 and (tmp_path / 'textures/choix/calques.png').exists()


def test_versions_reviennent_exactement(tmp_path):
    v = _outil('versions'); R = tmp_path / 'tete'
    for f, c in (('reglages.json', '{}'), ('textures/albedo.png', 'a'), ('travail/x/forme.json', 'f'), ('studio/jete.txt', 's')): (R / f).parent.mkdir(parents=True, exist_ok=True); (R / f).write_text(c)
    lit = lambda: {p.relative_to(R).as_posix(): (p.read_text(), p.stat().st_mtime_ns) for p in v._fichiers(R)}
    avant = lit(); i = v.garder(R, 'une', False, {'peau': 'photo'})
    (R / 'textures/albedo.png').write_text('autre'); (R / 'neuf.txt').write_text('n'); (R / 'travail/x/forme.json').unlink(); apres = lit()
    assert v.remettre(R, i)['peau'] == 'photo' and lit() == avant and not (R / 'studio').exists()
    v.remettre(R, v.liste(R)[0]['id']); assert lit() == apres          # et l'etat d'avant le retour n'est pas perdu
    for k in range(9): v.garder(R, str(k), True)
    L = v.liste(R); assert sum(x['auto'] for x in L) == v.AUTOS and any(x['id'] == i for x in L)      # celles de l'utilisateur restent


def test_version_incomplete_ne_change_rien(tmp_path):
    import pytest; v = _outil('versions'); R = tmp_path / 'tete'; R.mkdir(); (R / 'a.txt').write_text('1'); i = v.garder(R, 'une'); (R / 'a.txt').write_text('2')
    for o in (R / 'versions/objets').iterdir(): o.unlink()
    with pytest.raises(ValueError): v.remettre(R, i)
    assert (R / 'a.txt').read_text() == '2'


def test_recalcul_garde_une_version_et_la_peinture(tmp_path):
    code = (RACINE / 'tete/atelier.py').read_text(encoding='utf-8'); assert code.index("'Avant le recalcul'") < code.index('subprocess.Popen(cmd')
    t = _outil('textures_choix'); O = tmp_path / 'textures/choix'; O.mkdir(parents=True)
    for f in ('brute.png', 'calques.png', 'masque_0.png'): (O / f).write_bytes(b'x')
    (O / 'calques.json').write_text('{"detail": 6, "calques": [{"src": "photo"}]}'); t.effacer(tmp_path)
    assert sorted(p.name for p in O.iterdir()) == ['calques.json', 'masque_0.png'] and t.lire_calques(tmp_path)['a_refaire'] is True


def test_post_ne_masque_pas_les_imports_image():
    """Le depot photo et le masque de fusion partagent les imports globaux."""
    import symtable
    p = RACINE / 'tete/atelier.py'
    table = symtable.symtable(p.read_text(encoding='utf-8'), str(p), 'exec')
    handlers = [m for c in table.get_children() if c.get_type() == 'class'
                for m in c.get_children() if m.get_name() == 'do_POST']
    assert handlers
    for handler in handlers:
        for name in ('Image', 'io'):
            assert handler.lookup(name).is_global(), name


def test_essai_focale_unique():
    """Le navigateur transmet la focale et le worker ne lance plus de balayage."""
    js = (RACINE / 'tete/atelier.js').read_text(encoding='utf-8')
    assert "photo: p.chemin, focale: p.focale || 'auto'" in js
    for nom in ('atelier.py', 'photos_outils.py'):
        code = (RACINE / 'tete' / nom).read_text(encoding='utf-8')
        assert 'len(F) > 1' in code
    code = (RACINE / 'tete/photos_outils.py').read_text(encoding='utf-8')
    assert 'if not F and (Path(RAC)' in code
    assert 'F = [estime]' in code and 'FOCALES' not in code
    fn = next(x for x in ast.parse(code).body if isinstance(x, ast.FunctionDef) and x.name == 'essai_focale')
    assert sum(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == 'predict_image' for x in ast.walk(fn)) == 1
    assert 'rasterization' not in ast.unparse(fn) and 'visages(' not in ast.unparse(fn)
    assert 'apercu.splat' in ast.unparse(fn)


def test_apercu_splat_camera_native(tmp_path):
    import numpy as np
    # Charge uniquement le formateur sans les dépendances des workers.
    code = ast.parse((RACINE / 'tete/photos_outils.py').read_text(encoding='utf-8'))
    f = next(x for x in code.body if isinstance(x, ast.FunctionDef) and x.name == 'ecrit_apercu_splat')
    ns = {'np': np}
    exec(compile(ast.Module(body=[f], type_ignores=[]), '<apercu>', 'exec'), ns)
    P = np.array([[1., 2., 3.], [4., 5., 6.], [0., 0., -1.]])
    Q = np.tile([1., 0., 0., 0.], (3,1))
    S = np.ones_like(P) * .01
    O = np.array([.5, 1., 1.])
    C = np.tile([1., .5, 0.], (3,1))
    p = tmp_path / 'apercu.splat'
    n, z = ns['ecrit_apercu_splat'](p, P, Q, S, O, C)
    assert (n, z, p.stat().st_size) == (2, 4.5, 64)
    r = np.fromfile(p, dtype=[('p','<f4',3),('s','<f4',3),('c','u1',4),('q','u1',4)])
    np.testing.assert_array_equal(r['p'], P[[1,0]])
    np.testing.assert_allclose(r['s'], S[[1,0]])
    assert tuple(r['c'][0]) == (255,127,0,255)
    assert tuple(r['q'][0]) == (255,128,128,128)


def test_focale_mm_equivalente():
    import math
    f = _outil('focale_exif')
    assert math.isclose(f.en_pixels('45mm*2', (6000,4000)), f.en_pixels('90mm', (6000,4000)))
    assert math.isclose(f.en_pixels('90mm', (3000,2000)), f.en_pixels('90mm', (6000,4000))/2)
    assert f.en_pixels('300mm', (6000,4000)) != f.en_pixels('300', (6000,4000))



def test_generation_separee_et_navigation():
    def lit(p): return (RACINE / 'tete' / p).read_text(encoding='utf-8')
    js = lit('atelier.js')
    assert "['Analyser', [10]]" in js and '() => analysePanneau()' in js
    assert '+ reprendre() + workflowsPhotos()' in js
    assert 'etape === 10 && !occupe()' in js
    assert "if (etape === 0) etape = 7; await choisir(j.nom)" in js
    assert 'Génération multiple' in js and '3px solid #68aaff' in js
    assert "['deux', 'Les deux']" not in js
    tree = ast.parse(lit('splats_choix.py'))
    a = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'A_LA_CREATION' for t in n.targets))
    assert 'sharp_natif' in ast.literal_eval(a.value) and 'sharp' not in ast.literal_eval(a.value)
    assert 'ply_natif' in lit('sharp_natif.py')
    assert "if not multiple and len(voulus) > 1" in lit('atelier.py')
    assert "o.update(splats_moteur='non'" in lit('atelier.py')
    assert 'commande_creation(R, m, config)' in lit('splats_selection.py')


def test_crop_centre_focale():
    import math
    f = _outil('focale_exif')
    taille = (6000,4000); px = f.en_pixels('45mm*2', taille)
    rect, mm = f.crop_centre(taille,(.5,.5),px)
    assert rect == (1500,1000,4500,3000)
    assert math.isclose(mm,180)
    assert math.isclose(f.en_pixels(f'{mm}mm',(3000,2000)),px)
    rect, mm = f.crop_centre((601,401),(.4,.6),1000)
    assert rect[0]+rect[2] == 601 and rect[1]+rect[3] == 401
    assert math.isclose(f.en_pixels(f'{mm}mm',(rect[2]-rect[0],rect[3]-rect[1])),1000)

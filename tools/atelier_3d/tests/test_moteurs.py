"""Registre des moteurs : parametres, presets, commandes des moteurs externes. Aucun moteur n'est lance."""
import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import moteurs  # noqa: E402
import splats_choix  # noqa: E402


def test_defauts_et_presets_sont_valides():
    for m, M in moteurs.MOTEURS.items():
        d = moteurs.valeurs(m)
        assert d == {p['cle']: p['defaut'] for p in M['parametres']} and M['presets']['Défaut'] == {}
        for n in M['presets']:
            assert set(moteurs.valeurs(m, preset=n)) == set(d), (m, n)


def test_valeurs_refusees():
    for m, o in [('sharp', {'inconnu': 1}), ('sharp', {'marge': 2}), ('sapiens', {'pas': 1.5}), ('uika', {'camera_path': 'x'}), ('facelift', {'step_2D': float('nan')})]:
        with pytest.raises(ValueError):
            moteurs.valeurs(m, o)
    with pytest.raises(ValueError, match='preset'):
        moteurs.valeurs('cap4d', preset='absent')
    assert moteurs.relu('sharp', {'ancienne_cle': 1, 'caler': False})['caler'] is False


def test_methodes_de_l_atelier_gardent_leurs_reglages():
    assert set(splats_choix.METHODES) == {m for m, M in moteurs.MOTEURS.items() if not M['externe']}
    assert splats_choix.METHODES['sapiens'][1] == ['tete_sapiens', 'comble_flame']
    d = splats_choix.options('hybride', None)                      # memes valeurs qu'avant le registre
    assert (d['points'], d['dense'], d['coque_mm'], d['iterations_couleur'], d['lr_couleur']) == (800000, 10.0, 8.0, 300, 0.01)
    assert splats_choix.options('sharp', None)['force_calage'] == 0.7 and splats_choix.options('avatar', None)['pas'] == 300


def test_commandes_externes():
    u = moteurs.commandes('uika', moteurs.valeurs('uika', {'motion_dir': 'C:/m', 'save_video': False}, 'Tour en orbite'), 'e', 's')[0][1]
    assert u[1:5] == ['-m', 'uika.launch', 'infer.uika', '--config']
    assert {'inference.image_input=e', 'inference.motion_dir=C:/m', 'inference.camera_path=orbit', 'inference.save_video=false'} <= set(u)
    with pytest.raises(ValueError, match='motion_dir'):
        moteurs.commandes('uika', moteurs.valeurs('uika'), 'e', 's')
    f = moteurs.commandes('facelift', moteurs.valeurs('facelift', preset='Aperçu'), 'e', 's')[0][1]
    assert f[f.index('--step_2D') + 1] == '20' and f[f.index('--input_dir') + 1] == 'e'
    c = moteurs.commandes('cap4d', moteurs.valeurs('cap4d', preset='Rapide'), 'e', 's')
    assert [n for n, *_ in c] == ['suivi', 'vues', 'avatar', 'animation']
    assert 'configs/generation/low_quality.yaml' in c[1][1] and 'configs/avatar/low_quality.yaml' in c[2][1]
    assert c[3][1][c[3][1].index('--export_ply') + 1] == '1'
    a = moteurs.commandes('faceanything', moteurs.valeurs('faceanything', {'use_predicted_poses': True}, 'Géométrie seule'), 'e', 's')[0][1]
    assert a[a.index('--outputs') + 1] == 'ply,raw' and '--use-predicted-poses' in a and '--checkpoint' not in a
    u2 = moteurs.commandes('uvfacefusion', moteurs.valeurs('uvfacefusion'), 'e', 's')
    assert u2[1][1][-1] == u2[0][1][-1] == 's/pretraite'


def test_commandes_des_nouveaux_moteurs():
    C = lambda m, o=None, preset=None: moteurs.commandes(m, moteurs.valeurs(m, o, preset), 'e', 's')
    lam = C('lam', {'mouvement': 'C:/m/geste'})[0][1]
    assert {'image_input=e', 'motion_seqs_dir=C:/m/geste/', 'save_img=true', 'save_ply=true', 'video_dump=s/video'} <= set(lam)
    assert '--legacy' in C('iga', preset='Modèle de l’article')[0][1] and 'e/photo_000.png' in C('iga')[0][1]
    g = C('gagavatar')[0][1]; assert g[g.index('-d') + 1] == 'demos/drivers/vfhq_demo' and '-f' not in g
    h = C('safehair')[0][1]; assert '--seed' not in h and h[h.index('--iters') + 1] == '500'
    assert '--no_refine' in C('safehair', preset='Réseau seul')[0][1]
    assert C('lhmpp')[0][1][-2:] == ['--work_dir', 's/travail']
    p = C('pshuman', preset='Aperçu'); assert [n for n, *_ in p] == ['detourage', 'tri', 'maillage'] and 'recon_opt.iters=300' in p[2][1]
    assert C('vggtface')[1][1][1] == 'vggtface_infer.py'
    r = C('realdense', preset='Rapide')[0][1]; assert 'configs/model/vits.yaml' in r and '--no_compile' in r and '--fov_y_deg' not in r
    assert set(moteurs.RECOLTE) <= set(moteurs.MOTEURS)


def test_tri_des_photos_detourees_et_recolte(tmp_path):
    import subprocess
    e = tmp_path / 'e'; e.mkdir(); (e / 'photo_000.png').write_bytes(b'a'); (e / 'photo_000_rmbg.png').write_bytes(b'b')
    tri = moteurs.commandes('pshuman', moteurs.valeurs('pshuman'), e, 's')[1][1]
    subprocess.run([sys.executable, *tri[1:]], check=True)
    assert [p.name for p in (tmp_path / 'e_detoure').iterdir()] == ['photo_000_rmbg.png']
    (tmp_path / 'depot/render_results/GAGAvatar').mkdir(parents=True); (tmp_path / 'depot/render_results/GAGAvatar/a.jpg').write_bytes(b'x'); (tmp_path / 's').mkdir()
    moteurs.recolte(tmp_path / 'depot', moteurs.RECOLTE['gagavatar'], tmp_path / 's', 0)
    assert (tmp_path / 's/a.jpg').exists()


def test_photos_du_corps(tmp_path, monkeypatch):
    R = tmp_path / 'p'; (R / 'travail' / '9F-bake-uv-p-multi-20261216').mkdir(parents=True)
    (R / 'travail' / '9F-bake-uv-p-multi-20261216' / 'forme.json').write_text(json.dumps({'principale': 'a', 'vues': ['a']}))
    (R / 'reglages.json').write_text(json.dumps({'photos_corps': []}))
    monkeypatch.setitem(sys.modules, 'studio_serveur', types.SimpleNamespace(chemin_photo=lambda *a: None))
    with pytest.raises(SystemExit, match='Corps'):
        moteurs.photos_de(R, 'corps')


def test_vues_integrees(tmp_path):
    R = tmp_path / 'nom'; (R / 'export').mkdir(parents=True)
    C = lambda m, o: moteurs.commandes(m, moteurs.valeurs(m, o), 'e', 's', R)[0][1]
    with pytest.raises(ValueError, match='GLB'):
        C('orbite', {'comfy_dir': 'c'})
    (R / 'export/nom.glb').write_bytes(b'x')
    o = C('orbite', {'comfy_dir': 'c', 'angle': '360', 'turbo': True})
    assert o[o.index('--camera') + 1].endswith('export/nom_camera.json') and '--turbo' in o and '--images' not in o
    with pytest.raises(ValueError, match='orbite'):
        C('artifixer', {})
    assert C('multivues', {'source': 'v.mp4', 'equirect': True})[-1] == '--360'


def test_installation_presets_et_reglages_gardes(tmp_path, monkeypatch):
    monkeypatch.setattr(moteurs, 'CONFIG', tmp_path / 'moteurs_local.json')
    moteurs.regle_installation('lam', str(tmp_path), 'C:\\venv\\Scripts\\python.exe')
    assert moteurs.installation('lam')[0] == tmp_path
    with pytest.raises(ValueError, match='python'):
        moteurs.regle_installation('lam', '', 'C:/Windows/System32/cmd.exe')
    moteurs.regle_installation('lam', '', '')
    assert moteurs.config()['installations'] == {}
    moteurs.garde_preset('sharp', 'Le mien', {'marge': .4})
    assert moteurs.valeurs('sharp', preset='Le mien')['marge'] == .4 and any(p['perso'] for p in moteurs.fiche('sharp', {})['presets'])
    with pytest.raises(ValueError, match='fourni'):
        moteurs.garde_preset('sharp', 'Brut', {})
    moteurs.garde_preset('sharp', 'Le mien', None)
    assert 'Le mien' not in moteurs.presets('sharp')
    moteurs.garde(tmp_path, 'sharp', {'marge': .3})
    assert moteurs.gardes(tmp_path)['sharp']['marge'] == .3 and splats_choix.etat(tmp_path)[2]['valeurs']['marge'] == .3


def test_lancement_simule(tmp_path, monkeypatch, capsys):
    Image = pytest.importorskip('PIL.Image')
    R = tmp_path / 'essai'; (R / 'travail' / '9F-bake-uv-essai-multi-20261216').mkdir(parents=True)
    (R / 'travail' / '9F-bake-uv-essai-multi-20261216' / 'forme.json').write_text(json.dumps({'principale': 'a', 'vues': ['b', 'a']}))
    for v in 'ab':
        Image.new('RGB', (8, 8)).save(tmp_path / f'{v}.jpg')
    (R / 'reglages.json').write_text(json.dumps({'vues': {v: str(tmp_path / f'{v}.jpg') for v in 'ab'}}))
    faux = types.SimpleNamespace(chemin_photo=lambda rg, v, nom='': Path(rg['vues'][v]))   # le serveur du studio charge FLAME
    monkeypatch.setitem(sys.modules, 'studio_serveur', faux)
    for m, n in (('facelift', 1), ('cap4d', 2)):
        run = moteurs.lance(R, m, moteurs.valeurs(m), simuler=True)
        assert run['etat'] == 'simule' and run['cale_sur_la_tete'] is False
        assert len(list((R / 'splats/externe' / m / 'entrees').glob('*.png'))) == n
    assert 'MOTEUR_FINI=' in capsys.readouterr().out
    with pytest.raises(SystemExit, match='installe'):
        moteurs.lance(R, 'facelift', moteurs.valeurs('facelift'))
    assert [x['cle'] for x in moteurs.externes(R)] == ['uika', 'facelift', 'cap4d', 'faceanything', 'uvfacefusion', 'vggtface', 'lam', 'iga', 'gagavatar', 'safehair', 'lhmpp', 'pshuman', 'realdense', 'orbite', 'artifixer', 'multivues']
    assert all(x['manque'] and not x['fait'] for x in moteurs.externes(R))


def test_la_fiche_des_moteurs_suit_le_registre():
    doc = (Path(__file__).resolve().parents[3] / 'docs' / 'MOTEURS.md').read_text(encoding='utf-8')
    for M in moteurs.MOTEURS.values():
        assert f"### {M['nom']}" in doc
        assert all(f"(`{p['cle']}`)" in doc for p in M['parametres']) and all(n in doc for n in M['presets'])

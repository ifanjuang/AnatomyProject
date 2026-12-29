"""Registre des moteurs : parametres, presets, commandes des moteurs externes. Aucun moteur n'est lance."""
import os, json, struct
import sys
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import moteurs  # noqa: E402
import mesures
import sipp_client
import splats_choix  # noqa: E402


def test_defauts_et_presets_sont_valides():
    for m, M in moteurs.MOTEURS.items():
        d = moteurs.valeurs(m)
        assert d == {p['cle']: p['defaut'] for p in M['parametres']} and M['presets']['Défaut'] == {}
        for n in M['presets']:
            assert set(moteurs.valeurs(m, preset=n)) == set(d), (m, n)


def test_valeurs_refusees():
    for m, o in [('sharp', {'inconnu': 1}), ('sharp', {'marge': 2}), ('sapiens1', {'pas': 1.5}), ('uika', {'camera_path': 'x'}), ('facelift', {'step_2D': float('nan')})]:
        with pytest.raises(ValueError):
            moteurs.valeurs(m, o)
    with pytest.raises(ValueError, match='preset'):
        moteurs.valeurs('cap4d', preset='absent')
    assert moteurs.relu('sharp', {'ancienne_cle': 1, 'caler': False})['caler'] is False


def test_methodes_de_l_atelier_gardent_leurs_reglages():
    assert set(splats_choix.METHODES) == {m for m, M in moteurs.MOTEURS.items() if not M['externe']}
    assert splats_choix.METHODES['sapiens'][1] == splats_choix.METHODES['sapiens1'][1] == ['tete_sapiens', 'comble_flame']
    d = splats_choix.options('hybride', None)                      # memes valeurs qu'avant le registre
    assert (d['points'], d['dense'], d['coque_mm'], d['iterations_couleur'], d['lr_couleur']) == (800000, 10.0, 8.0, 300, 0.01)
    assert splats_choix.options('sharp', None)['force_calage'] == 0.7 and splats_choix.options('avatar', None)['pas'] == 300


def test_commandes_externes():
    u = moteurs.commandes('uika', moteurs.valeurs('uika', {'motion_dir': 'C:/m', 'save_video': False}, 'Tour en orbite'), 'e', 's')[1][1]
    assert u[1:5] == ['-m', 'uika.launch', 'infer.uika', '--config']
    assert {'inference.image_input=e', 'inference.motion_dir=C:/m', 'inference.camera_path=orbit', 'inference.save_video=false'} <= set(u)
    for m in ('uika', 'lam', 'gagavatar'):                                 # sans mouvement : les splats au repos, et rien d'autre
        (_, argv, dossier, env), = moteurs.commandes(m, moteurs.valeurs(m), 'e', 's'); assert argv[-4:] == [m, dossier.as_posix(), 'e', 's']
        assert argv[-5].endswith('avatars_splats.py') and env['HF_HUB_OFFLINE'] == '1'
    w = moteurs.commandes('worldmirror', moteurs.valeurs('worldmirror', {'confidence_percentile': 20}), 'e', 's')[0][1]
    assert w[w.index('--strict_output_path') + 1] == 's' and '--apply_confidence_mask' in w and '--no_interactive' in w
    assert '--apply_confidence_mask' not in moteurs.commandes('worldmirror', moteurs.valeurs('worldmirror'), 'e', 's')[0][1]
    (_, w, _, env), = moteurs.commandes('worldmirror3', moteurs.valeurs('worldmirror3'), 'e', 's'); assert w[w.index('--output') + 1] == 's/points' and '--no-visibility-filter' in w and env['WM_BACKEND'] == 'torch'
    f = moteurs.commandes('facelift', moteurs.valeurs('facelift', preset='Aperçu'), 'e', 's')[0][1]
    assert f[f.index('--step_2D') + 1] == '20' and f[f.index('--input_dir') + 1] == 'e'
    c = moteurs.commandes('cap4d', moteurs.valeurs('cap4d', preset='Rapide'), 'e', 's')
    assert [n for n, *_ in c] == ['suivi', 'vues', 'avatar', 'animation']
    assert 'configs/generation/low_quality.yaml' in c[1][1] and 'configs/avatar/low_quality.yaml' in c[2][1]
    assert c[3][1][c[3][1].index('--export_ply') + 1] == '1'
    a = moteurs.commandes('faceanything', moteurs.valeurs('faceanything', {'use_predicted_poses': True}, 'Géométrie seule'), 'e', 's')[0][1]
    assert a[a.index('--outputs') + 1] == 'ply,raw' and '--use-predicted-poses' in a and a[a.index('--checkpoint') + 1].endswith('checkpoint.pt') and a[1].endswith('faceanything_complet.py')
    u2 = moteurs.commandes('uvfacefusion', moteurs.valeurs('uvfacefusion'), 'e', 's')
    assert u2[1][1][-1] == u2[0][1][-1] == 's/pretraite'
    assert u2[0][3]['PIXEL3DMM_CODE_BASE'].endswith('pixel3dmm') and len(moteurs.poids('uvfacefusion', {})) == 2


def test_commandes_des_nouveaux_moteurs():
    C = lambda m, o=None, preset=None: moteurs.commandes(m, moteurs.valeurs(m, o, preset), 'e', 's')
    lam = C('lam', {'mouvement': 'C:/m/geste'})[1][1]
    assert {'image_input=e', 'motion_seqs_dir=C:/m/geste/', 'save_img=true', 'save_ply=true', 'video_dump=s/video'} <= set(lam)
    assert '--legacy' in C('iga', preset='Modèle de l’article')[0][1] and 'e/photo_000.png' in C('iga')[0][1]
    g = C('gagavatar', {'pilote': 'C:/m/visages'})[1][1]; assert g[g.index('-d') + 1] == 'C:/m/visages' and '-f' not in g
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
    with pytest.raises(ValueError, match='confirmation'):
        moteurs.garde_preset('sharp', 'Le mien', {'marge': .5})
    with pytest.raises(ValueError, match='confirmation'):
        moteurs.garde_preset('sharp', 'Le mien', None)
    moteurs.garde_preset('sharp', 'Le mien', {'marge': .5}, confirme=True)
    moteurs.garde_preset('sharp', 'Le mien', None, confirme=True)
    H = moteurs.config()['historique_presets']['sharp']['Le mien']
    assert [h['valeurs']['marge'] for h in H] == [.4, .5]
    assert 'Le mien' not in moteurs.presets('sharp')
    moteurs.garde(tmp_path, 'sharp', {'marge': .3})
    assert moteurs.gardes(tmp_path)['sharp']['marge'] == .3 and next(x for x in splats_choix.etat(tmp_path) if x['cle'] == 'sharp')['valeurs']['marge'] == .3


def test_corps_up2you_sipp_etchx(tmp_path):
    R = tmp_path / 'p'; R.mkdir()
    C = lambda m, o=None: moteurs.commandes(m, moteurs.valeurs(m, o), 'e', 's', R)
    assert C('up2you')[0][1][-4:] == ['--data_dir', 'e', '--output_dir', 's']
    with pytest.raises(ValueError, match='stature, masse, sexe'):
        C('sipp')
    mesures.ecrit(R, {'stature_cm': '175,5', 'masse_kg': 70, 'sexe': 'female'})
    o = C('sipp')[0][1]; assert o[o.index('--taille') + 1] == '1.755' and o[o.index('--sexe') + 1] == 'female'
    with pytest.raises(ValueError, match='python'):
        C('etchx', {'maillage': 'a.obj', 'python2': 'C:/x/cmd.exe'})
    assert C('etchx', {'maillage': 'a.obj', 'python2': 'C:/v/python.exe', 'mains': True})[1][1][-1] == '--hand'


def test_gaussianavatar_prepare_une_video(tmp_path):
    import gsavatar_lance as G, pickle
    v = moteurs.valeurs('gsavatar', {'donnees': 'v', 'genre': 'female', 'apparence': True}); c = moteurs.commandes('gsavatar', v, 'e', 's')[0][1]; assert c[1].endswith('gsavatar_lance.py') and c[-1] == '--apparence' and c[c.index('--genre') + 1] == 'female'
    assert [Path(x['fichier']).name for x in moteurs.poids('gsavatar', v)] == [Path(f).name for f in (*G.FICHIERS, G.modele('female'))] and len(G.absents(tmp_path, 'neutral')) == 5
    with pytest.raises(ValueError): moteurs.commandes('gsavatar', moteurs.valeurs('gsavatar'), 'e', 's')
    a, b = G.parts(30); assert not set(a) & set(b) and len(a) == 24 and len(b) == 3
    uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1.]]); F = np.array([[0, 1, 2], [0, 2, 3]]); f, B = G.carte_uv(uv, F, 16); P = G.positions(np.c_[uv, uv[:, :1]], F, (f, B))
    assert (f >= 0).all() and np.allclose(P[0, 0], [.5 / 16, 1 - .5 / 16, .5 / 16], atol=1e-6)      # ligne 0 en haut
    D = tmp_path / 'v'; [(D / k).mkdir(parents=True) for k in ('images', 'masks')]; n = 12; bon = dict(betas=np.zeros((1, 10)), global_orient=np.zeros((n, 3)), body_pose=np.zeros((n, 69)), transl=np.zeros((n, 3)))
    for i in range(n): (D / f'images/{i:03d}.png').write_bytes(b''); (D / f'masks/{i:03d}.png').write_bytes(b'')
    np.savez(D / 'cameras.npz', intrinsic=np.eye(3), extrinsic=np.eye(4)); np.savez(D / 'poses_optimized.npz', **bon); assert G.lit_donnees(D)[5].shape == (n, 72)
    for faux in ({'transl': np.zeros((n - 1, 3))}, {'body_pose': np.zeros((n, 63))}, {'transl': np.full((n, 3), np.nan)}):
        np.savez(D / 'poses_optimized.npz', **{**bon, **faux})
        with pytest.raises(SystemExit): G.lit_donnees(D)
    (D / 'masks/003.png').unlink()
    with pytest.raises(SystemExit, match='masque'): G.lit_donnees(D)
    G.ecrit_ply(tmp_path / 'c.ply', np.zeros((5, 3)), np.ones((5, 3)) * .5, np.ones((5, 3)) * .01); import nuage_libre; assert nuage_libre.en_splats(tmp_path / 'c.ply') and nuage_libre.SORTIES['gsavatar'][0] == 'corps'
    q = tmp_path / G.modele('male'); q.parent.mkdir(parents=True); np.savez(q.with_suffix('.npz'), v_template=np.zeros((6890, 3)), weights=np.zeros((6890, 24)), J_regressor=np.zeros((24, 6890)))
    assert len(G.absents(tmp_path, 'male')) == 4 and len(G.absents(tmp_path, 'female')) == 5; G.sans_chumpy(G.source_smpl(tmp_path, 'male'), tmp_path / 'm.pkl'); assert pickle.load(open(tmp_path / 'm.pkl', 'rb'))['weights'].shape == (6890, 24)
    np.savez(tmp_path / 'autre.npz', eigvec=np.zeros((6890, 3, 8)))
    with pytest.raises(SystemExit, match='SMPL'): G.sans_chumpy(tmp_path / 'autre.npz', tmp_path / 'x.pkl')
    with open(tmp_path / 'mal.pkl', 'wb') as h: pickle.dump(os.system, h)
    with pytest.raises(pickle.UnpicklingError): G.sans_chumpy(tmp_path / 'mal.pkl', tmp_path / 'x.pkl')


def test_sipp_reste_sur_ce_poste(tmp_path):
    assert sipp_client.local('http://127.0.0.1:8080/') == 'http://127.0.0.1:8080'
    for u in ('http://exemple.fr:8080', 'https://127.0.0.1', 'file:///etc/passwd', 'http://127.0.0.1.exemple.fr'):
        with pytest.raises(ValueError):
            sipp_client.local(u)
    (tmp_path / 'p.png').write_bytes(b'IMG')
    corps, type_ = sipp_client.formulaire({'gender': 'male'}, tmp_path / 'p.png')
    assert b'name="gender"\r\n\r\nmale' in corps and b'IMG' in corps and type_.split('=')[1].encode() in corps


def test_mesures_et_hauteur_du_modele(tmp_path):
    assert mesures.ecrit(tmp_path, {'stature_cm': '', 'tour_taille_cm': '80', 'sexe': 'x'}) == {'tour_taille_cm': 80.0}
    with pytest.raises(ValueError):
        mesures.ecrit(tmp_path, {'stature_cm': 30})
    assert mesures.hauteur_modele(tmp_path) is None and mesures.facteur_stature(tmp_path) == 1.0
    C = tmp_path / 'corps'; C.mkdir()
    P = np.array([[0, -1.5, 0], [0, 0, 0], [.1, 0, 0]], np.float32).tobytes()
    g = json.dumps({'accessors': [{'bufferView': 0, 'count': 3}], 'bufferViews': [{'byteOffset': 0, 'byteLength': len(P)}], 'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}]}).encode()
    g += b' ' * (-len(g) % 4)
    (C / 'corps.glb').write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(g) + len(P)) + struct.pack('<II', len(g), 0x4E4F534A) + g + struct.pack('<II', len(P), 0x004E4942) + P)
    np.savez(C / 'tete_col.npz', V=np.array([[0, .2, 0]]))
    (C / 'corps.json').write_text(json.dumps({'rotation': np.eye(3).tolist()}))
    assert abs(mesures.hauteur_modele(tmp_path) - 1.7) < 1e-6
    mesures.ecrit(tmp_path, {'stature_cm': 187, 'caler_export': True})
    assert abs(mesures.facteur_stature(tmp_path) - 1.1) < 1e-6 and mesures.etat(tmp_path)['hauteur_modele_cm'] == 170.0


def test_lancement_simule(tmp_path, monkeypatch, capsys):
    Image = pytest.importorskip('PIL.Image')
    R = tmp_path / 'essai'; (R / 'travail' / '9F-bake-uv-essai-multi-20261216').mkdir(parents=True)
    (R / 'travail' / '9F-bake-uv-essai-multi-20261216' / 'forme.json').write_text(json.dumps({'principale': 'a', 'vues': ['b', 'a']}))
    for v in 'ab':
        Image.new('RGB', (8, 8)).save(tmp_path / f'{v}.jpg')
    (R / 'reglages.json').write_text(json.dumps({'vues': {v: str(tmp_path / f'{v}.jpg') for v in 'ab'}}))
    faux = types.SimpleNamespace(chemin_photo=lambda rg, v, nom='': Path(rg['vues'][v]))   # le serveur du studio charge FLAME
    monkeypatch.setitem(sys.modules, 'studio_serveur', faux)
    for m, n in (('sharp_natif', 0), ('facelift', 1), ('cap4d', 2)):
        actif = R / 'splats/externe' / m / 'sortie'
        actif.mkdir(parents=True)
        temoin = actif / 'precedent.ply'; temoin.write_bytes(b'precedent')
        run = moteurs.lance(R, m, moteurs.valeurs(m), simuler=True)
        assert temoin.read_bytes() == b'precedent'
        assert not (actif.parent / 'run.json').exists()
        assert run['etat'] == 'simule' and run['cale_sur_la_tete'] is False
        assert len(list((Path(run['dossier_execution']) / 'entrees').glob('*.png'))) == n
    assert 'MOTEUR_FINI=' in capsys.readouterr().out
    with pytest.raises(SystemExit, match='installe'):
        moteurs.lance(R, 'facelift', moteurs.valeurs('facelift'))
    assert [x['cle'] for x in moteurs.externes(R)] == ['sharp_natif', 'uika', 'facelift', 'orbite360', 'cap4d', 'faceanything', 'uvfacefusion', 'vggtface', 'lam', 'iga', 'gagavatar', 'worldmirror', 'worldmirror3', 'safehair', 'lhmpp', 'pshuman', 'realdense', 'up2you', 'sipp', 'etchx', 'gsavatar', 'gtavatar', 'persona', 'disco4d', 'spark', 'webavatar', 'orbite', 'artifixer', 'multivues']
    assert all(x['manque'] and not x['fait'] for x in moteurs.externes(R))


def test_la_fiche_des_moteurs_suit_le_registre():
    doc = (Path(__file__).resolve().parents[3] / 'docs' / 'MOTEURS.md').read_text(encoding='utf-8')
    for M in moteurs.MOTEURS.values():
        assert f"### {M['nom']}" in doc
        assert all(f"(`{p['cle']}`)" in doc for p in M['parametres']) and all(n in doc for n in M['presets'])


def test_generation_integrite_et_sources(tmp_path):
    identifiant = 'a' * 32
    D = tmp_path / 'splats/generations/sharp' / identifiant
    D.mkdir(parents=True)
    sources = {}
    for cle in ('camera', 'forme', 'reglages', 'photo:face'):
        p = tmp_path / cle.replace(':', '_')
        p.write_bytes(cle.encode())
        sources[cle] = {'chemin': str(p), **splats_choix.empreinte(p)}
    ply = D / 'tete_sharp.ply'
    ply.write_bytes(b'fixture')
    j = splats_choix.manifeste(D, 'sharp', {}, sources, {})
    assert j['schema'] == 1 and j['id'] == identifiant
    assert j['sorties'] == ['tete_sharp.ply']
    assert not (D / 'generation.json.tmp').exists()
    v = splats_choix.verifier_generation(tmp_path, 'sharp', identifiant)
    assert (v['integrite'], v['sources'], v['activation']) == ('verifiee', 'identiques', False)
    (tmp_path / 'camera').write_bytes(b'change')
    v = splats_choix.verifier_generation(tmp_path, 'sharp', identifiant)
    assert v['sources_modifiees'] == ['camera'] and v['integrite'] == 'verifiee'
    ply.write_bytes(b'altered')
    assert splats_choix.verifier_generation(tmp_path, 'sharp', identifiant)['integrite'] == 'alteree'
    ply.unlink()
    assert splats_choix.verifier_generation(tmp_path, 'sharp', identifiant)['sorties_invalides'] == ['tete_sharp.ply']


def test_generation_ancienne_et_identifiant_invalide(tmp_path):
    identifiant = 'b' * 32
    D = tmp_path / 'splats/generations/sharp' / identifiant
    D.mkdir(parents=True)
    (D / 'generation.json').write_text(json.dumps({'moteur': 'sharp'}))
    assert splats_choix.verifier_generation(tmp_path, 'sharp', identifiant)['integrite'] == 'inconnue'
    with pytest.raises(ValueError):
        splats_choix.verifier_generation(tmp_path, 'sharp', '../ailleurs')


def test_capacites_de_tous_les_moteurs():
    for m in moteurs.MOTEURS:
        c = moteurs.capacites(m)
        assert c['schema'] == 2
        assert c['representations'], m
        assert c['representations'] == [s['type'] for s in c['sorties_declarees']]
        assert len(set(c['representations'])) == len(c['representations'])
        assert c['sorties_multiples'] == (len(c['representations']) > 1)
        assert all(s['qualification'] == 'non_evaluee' and s['import_v3'] == 'non_evalue' for s in c['sorties_declarees'])
    assert 'nuage_points' in moteurs.capacites('faceanything')['representations']
    assert 'gs_statique' not in moteurs.capacites('faceanything')['representations']
    assert 'video' in moteurs.capacites('uika')['representations']


def faux_moteur(tmp_path, monkeypatch, etat):
    """moteur externe factice : écrit un fichier dans un sous-dossier, ou échoue si etat['code']"""
    import sys
    code = "import sys,pathlib; p=pathlib.Path(sys.argv[1])/'sous'; p.mkdir(); (p/'gaussians.ply').write_text(sys.argv[3]); sys.exit(int(sys.argv[2]))"
    monkeypatch.setattr(moteurs, 'manque', lambda m: [])
    monkeypatch.setattr(moteurs, 'commandes', lambda m, v, e, s, tete=None: [('essai', [sys.executable, '-c', code, str(s), str(etat['code']), etat['texte']], tmp_path, {})])
    monkeypatch.setattr(moteurs, 'photos_de', lambda R, l: [])
    monkeypatch.setattr(moteurs, 'prepare_photos', lambda p, e: None)
    monkeypatch.setattr(moteurs, 'config', lambda: {'installations': {}, 'presets': {}, 'historique_presets': {}})


def test_publication_sans_double_purge_et_echec(tmp_path, monkeypatch):
    etat = {'code': 0, 'texte': ''}; faux_moteur(tmp_path, monkeypatch, etat)
    R = tmp_path / 'tete'; R.mkdir(); G = R / 'splats/generations/facelift'; actif = R / 'splats/externe/facelift'
    for k in range(5):
        etat['texte'] = f'sortie {k}'; moteurs.lance(R, 'facelift', {})
    assert (actif / 'sortie/sous/gaussians.ply').read_text() == 'sortie 4'
    assert len(list(R.rglob('gaussians.ply'))) == moteurs.registre_generations.GARDE     # une seule copie de chacune
    publiee = json.loads((actif / 'run.json').read_text(encoding='utf-8'))['generation']
    assert not (G / publiee / 'sortie').exists()                                          # déplacée, pas copiée
    for d in G.iterdir():                                                                  # les autres restent vérifiables
        if d.name != publiee:
            v = moteurs.registre_generations.verifier_generation(d, 'facelift', d.name)
            assert v['integrite'] == 'verifiee', v
    etat['code'] = 1
    with pytest.raises(SystemExit, match='echec'):
        moteurs.lance(R, 'facelift', {})
    d = moteurs.dernier(R, 'facelift')
    assert d['etat'] == 'fini' and 'echec' in d['dernier_echec']['etat']
    assert (actif / 'sortie/sous/gaussians.ply').read_text() == 'sortie 4'
    fiche = next(x for x in moteurs.externes(R) if x['cle'] == 'facelift')
    assert fiche['fait'] and 'echec' in fiche['echec']
    etat['code'] = 0; etat['texte'] = 'sortie 6'; moteurs.lance(R, 'facelift', {})
    assert 'dernier_echec' not in moteurs.dernier(R, 'facelift')


def test_publication_annulee_si_les_metadonnees_echouent(tmp_path, monkeypatch):
    etat = {'code': 0, 'texte': 'avant'}; faux_moteur(tmp_path, monkeypatch, etat)
    R = tmp_path / 'tete'; R.mkdir(); actif = R / 'splats/externe/facelift'
    moteurs.lance(R, 'facelift', {}); avant = (actif / 'run.json').read_bytes()
    vrai = moteurs.ecrit_json

    def refuse(p, j):
        if p == actif / 'run.json': raise OSError('disque plein')
        vrai(p, j)
    monkeypatch.setattr(moteurs, 'ecrit_json', refuse)
    etat['texte'] = 'apres'
    with pytest.raises(OSError):
        moteurs.lance(R, 'facelift', {})
    assert (actif / 'sortie/sous/gaussians.ply').read_text() == 'avant' and (actif / 'run.json').read_bytes() == avant


def test_ressources_groupees_et_chemins_refuses(tmp_path):
    g = moteurs.registre_generations
    A = [{'nom': n, 'type_detecte': 'gs'} for n in ('a.ply', 'b.ply')]
    R = g.ressources_de(A, [{'id': 'corps', 'type': 'gs_statique', 'artefacts': ['a.ply']}])
    assert [r['id'] for r in R] == ['corps', 'fichier:b.ply']
    with pytest.raises(ValueError):
        g.ressources_de(A, [{'id': 'x', 'type': 't', 'artefacts': ['absent.ply']}])
    assert not any(g.chemin_sortie_valide(tmp_path, n) for n in ('../x', '/x', 'a\\b', 'c:x', ''))
    assert g.chemin_sortie_valide(tmp_path, 'sous/a.ply')


def test_gtavatar_persona_disco4d(tmp_path, monkeypatch):
    """les lignes suivent les scripts lus dans les depots ; les petites etapes (copie, ecriture) sont executees pour de vrai"""
    import subprocess
    C = lambda m, v, s: moteurs.commandes(m, moteurs.valeurs(m, v), tmp_path / 'e', s, tmp_path)
    with pytest.raises(ValueError, match='prétraitée'): C('gtavatar', {}, tmp_path / 's')
    g = C('gtavatar', {'donnees': str(tmp_path), 'epochs': 5}, tmp_path / 'g/sortie')
    assert [x[0] for x in g] == ['donnees', 'entrainement', 'rendus'] and g[2][1][g[2][1].index('--resume_epoch') + 1] == '5'
    subprocess.run([sys.executable, *g[0][1][1:]], check=True)
    assert f'train_dirs: ["{tmp_path.as_posix()}"]' in (tmp_path / 'g/sortie/donnees.yaml').read_text(encoding='utf-8')

    p = C('persona', {}, tmp_path / 'abc/sortie')
    assert [x[0] for x in p][:4] == ['photo', 'preparation', 'vues generees', 'transfert'] and p[1][1][-1].endswith('/atelier_abc')
    with pytest.raises(ValueError, match='espace'): C('persona', {}, tmp_path / 'a b/sortie')

    d = C('disco4d', {}, tmp_path / 'xyz/sortie')
    assert [x[0] for x in d] == ['photo', 'preparation', 'maillage', 'separation', 'gaussiennes', 'recolte'] and '--recenter' in d[1][1]
    (tmp_path / 'src').mkdir(); (tmp_path / 'src/a.txt').write_text('x'); (tmp_path / 'f.png').write_bytes(b'y')
    subprocess.run([sys.executable, '-c', moteurs.COPIE, str(tmp_path / 'src'), str(tmp_path / 'dst/d'), str(tmp_path / 'f.png'), str(tmp_path / 'n/f.png')], check=True)
    assert (tmp_path / 'dst/d/a.txt').read_text() == 'x' and (tmp_path / 'n/f.png').read_bytes() == b'y'


def test_spark(tmp_path):
    C = lambda v: moteurs.commandes('spark', moteurs.valeurs('spark', v), tmp_path / 'e', tmp_path / 's', tmp_path)
    with pytest.raises(ValueError): C({})
    _, argv, dossier, _ = C({'donnees': str(tmp_path), 'sequences': '1  3', 'iterations': 600})[0]
    assert dossier.name == 'MultiFLARE' and argv[argv.index('--train_dir') + 1:argv.index('--output_dir')] == ['1', '3'] and argv[-1] == '600'


def test_webavatar(tmp_path):
    C = lambda v: moteurs.commandes('webavatar', moteurs.valeurs('webavatar', v), tmp_path / 'e', tmp_path / 's', tmp_path)
    with pytest.raises(ValueError): C({'donnees': str(tmp_path)})
    v = {'donnees': str(tmp_path), 'config': 'config/avrex_a.yaml', 'iterations': 20000}
    assert [x[0] for x in C(v)] == ['poids_lbs', 'entrainement', 'rendus']
    (tmp_path / 'gaussian').mkdir(); (tmp_path / 'gaussian/lbs_weights_grid.npz').write_bytes(b'x')
    L = C(v); assert [x[0] for x in L] == ['entrainement', 'rendus'] and L[0][1][-1] == '20000'


def test_recette_facelift_va_jusqu_au_bout(tmp_path, monkeypatch):
    import installe
    d, py = tmp_path / 'depot', tmp_path / 'venv/Scripts/python.exe'; d.mkdir(); (d / 'x').write_text('x'); py.parent.mkdir(parents=True); py.write_text('')
    monkeypatch.setattr(installe, 'dossiers', lambda m: ('a/b', 'c' * 40, False, d, py)); monkeypatch.setattr(installe.moteurs, 'installation', lambda m: (d, Path(py)))
    lignes = [l for _, l, _ in installe.requis('facelift')[0]]
    assert any(l.startswith('onnxruntime==') for l in lignes) and lignes[-1].startswith('diff-gaussian-rasterization @ git+https://')
    monkeypatch.setattr(installe, 'dependances', lambda m: [{'cle': f'paquet:{n}', 'action': 'Installer'} for n, _, _ in installe.requis(m)[0]])
    C = installe.etapes('facelift', 'paquets')
    assert '--index-url' in C[0] and '--no-build-isolation' in C[-1] and C[-1][-1].startswith('diff-gaussian-rasterization @')


def test_poids_attendus(tmp_path, monkeypatch):
    monkeypatch.setattr(moteurs, 'installation', lambda m: (tmp_path, tmp_path / 'py'))
    v = moteurs.valeurs('gagavatar'); assert [x['present'] for x in moteurs.poids('gagavatar', v)] == [False]
    (tmp_path / 'assets').mkdir(); (tmp_path / 'assets/GAGAvatar.pt').write_bytes(b'x'); assert moteurs.poids('gagavatar', v)[0]['present']
    (tmp_path / 'checkpoints').mkdir(); assert not moteurs.poids('iga', moteurs.valeurs('iga'))[0]['present']     # dossier vide
    assert moteurs.poids('realdense', moteurs.valeurs('realdense', {'modele': 'vits'}))[0]['fichier'].endswith('/vits.pth')
    assert moteurs.poids('cap4d', moteurs.valeurs('cap4d')) == []
    cles = {m: {p['cle'] for p in moteurs.MOTEURS[m]['parametres']} for m in moteurs.POIDS}
    assert all(c is None or c in cles[m] for m, L in moteurs.POIDS.items() for c, _ in L)


def test_dependances(tmp_path, monkeypatch):
    import installe, sys
    d = tmp_path / 'depot'; py = d / 'venv/bin/python'; monkeypatch.setattr(moteurs, 'installation', lambda m: (d, py))
    assert set(installe.DEPOTS) == {m for m, M in moteurs.MOTEURS.items() if M['externe']} - {'orbite', 'orbite360', 'multivues', 'sharp_natif'}
    assert len({c for _, c, _ in installe.DEPOTS.values()}) == len(installe.DEPOTS) and all(len(c) == 40 for _, c, _ in installe.DEPOTS.values())
    assert not any(x['action'] for x in installe.dependances('sharp_natif'))
    D = [x for x in installe.dependances('uika') if not x['cle'].startswith(('outil:', 'poids'))]; assert [(x['cle'], x['action']) for x in D] == [('depot', 'Installer'), ('env', 'Installer')]
    assert installe.etapes('uika', 'depot')[0][1] == 'clone'
    d.mkdir(); (d / 'requirements.txt').write_text('numpy==0.0.1\n# c\n-e .\ngit+https://exemple/x\nabsent-paquet>=1  # c\n', encoding='utf-8')
    # installation faite a la main : rien n'est propose
    py.parent.mkdir(parents=True); py.write_text('', encoding='utf-8'); monkeypatch.setattr(installe, 'installees', lambda p, n: {'numpy': '2.0'})
    D = installe.dependances('uika'); assert not any(x['action'] for x in D) and sum(x['cle'] == 'main' for x in D) == 2
    with pytest.raises(ValueError): installe.etapes('uika', 'paquets')
    (d / 'venv' / installe.MARQUE).write_text('', encoding='utf-8')
    A = {x['cle']: x['action'] for x in installe.dependances('uika')}
    assert A['paquet:numpy'] == 'Mettre à jour' and A['paquet:absent-paquet'] == 'Installer' and A['depot'] is None
    assert installe.etapes('uika', 'paquets')[0][-2:] == ['numpy==0.0.1', 'absent-paquet>=1']
    with pytest.raises(ValueError): installe.etapes('uika', 'paquet:requests')
    # plus rien ne manque : on propose de reinstaller
    monkeypatch.setattr(installe, 'installees', lambda p, n: {'numpy': '0.0.1', 'absent-paquet': '2'})
    assert {x['cle']: x['action'] for x in installe.dependances('uika')}['paquet:numpy'] == 'Réinstaller'
    assert '--force-reinstall' in installe.etapes('uika', 'paquets')[0] and '--clear' not in installe.commandes_prevues('uika', 'paquets')[0]
    assert '--clear' in installe.etapes('uika', 'env')[0]


def test_installation_depot(tmp_path, monkeypatch):
    import installe, types
    d = tmp_path / 'depot'; monkeypatch.setattr(moteurs, 'installation', lambda m: (d, d / 'venv/bin/python'))
    def faux(argv, env):
        if argv[1] == 'clone': (Path(argv[-1]) / '.git').mkdir(parents=True)
        return types.SimpleNamespace(returncode=0)
    installe.installe('facelift', 'depot', lance=faux)
    assert (d / '.git' / installe.MARQUE).is_file()


def test_recettes(tmp_path, monkeypatch):
    import installe
    d = tmp_path / 'depot'; py = d / 'venv/bin/python'; monkeypatch.setattr(moteurs, 'installation', lambda m: (d, py))
    assert all(installe.PAQUET.fullmatch(l) for R in installe.RECETTES.values() for l in [*R.get('torch', ([],))[0], *R.get('paquets', [])])
    (d / '.git').mkdir(parents=True); (d / '.git' / installe.MARQUE).write_text(''); (d / 'venv').mkdir(); (d / 'venv' / installe.MARQUE).write_text('')
    C = installe.etapes('facelift', 'paquets')
    assert C[0][4:] == ['--index-url', installe.TORCH + 'cu124', 'torch==2.4.0', 'torchvision==0.19.0']
    assert [c[4:] for c in C if '--no-deps' in c] == [['--no-deps', 'facenet-pytorch']]
    D = {x['cle']: x['action'] for x in installe.dependances('gagavatar')}
    assert D['web:GAGAvatar.pt'] == 'Installer' and D['web:demos.tar'] == 'Installer'
    assert 'flame' in installe.commandes_prevues('gagavatar', 'web:FLAME_with_eye.pt')[0]


def test_telechargement(tmp_path):
    import installe, io, tarfile as T
    brut = io.BytesIO()
    with T.open(fileobj=brut, mode='w') as t:
        i = T.TarInfo('a.txt'); i.size = 2; t.addfile(i, io.BytesIO(b'ok'))
    b = brut.getvalue(); (tmp_path / '.git').mkdir()
    with pytest.raises(SystemExit): installe.telecharge(('web', 'u', tmp_path / 'x.pt', 9, False, ''), tmp_path, ouvre=lambda u: io.BytesIO(b'court'))
    assert not (tmp_path / 'x.pt').exists()
    installe.telecharge(('web', 'u', tmp_path / 'tmp/x.tar', len(b), True, ''), tmp_path, ouvre=lambda u: io.BytesIO(b))
    assert (tmp_path / 'a.txt').read_text() == 'ok' and (tmp_path / '.git' / f'{installe.MARQUE}-x.tar').is_file()


def test_prerequis(monkeypatch):
    import installe
    monkeypatch.setattr(installe.shutil, 'which', lambda n: 'winget' if n == 'winget' else None)
    L = {x['cle']: x for x in installe.prerequis('lam', cherche=lambda o, v: None)}
    assert set(L) == {'outil:git', 'outil:pilote', 'outil:python', 'outil:cuda', 'outil:msvc'}
    assert L['outil:pilote']['action'] is None and L['outil:cuda']['action'] == 'Installer' and '2019' in L['outil:msvc']['etat']
    assert not installe.manquants(L.values())                  # jamais installés par le bouton principal
    monkeypatch.setattr(installe, 'trouve', lambda o, v='': None)
    assert installe.etapes('lam', 'outil:cuda')[0][4:7] == ['Nvidia.CUDA', '--version', '11.8']
    with pytest.raises(ValueError): installe.etapes('lam', 'outil:pilote')
    monkeypatch.setattr(installe.shutil, 'which', lambda n: None)
    assert not any(x['action'] for x in installe.prerequis('lam', cherche=lambda o, v: None))


def test_installation_coupee(tmp_path, monkeypatch):
    import installe, types
    d = tmp_path / 'depot'; py = d / 'venv/bin/python'; monkeypatch.setattr(moteurs, 'installation', lambda m: (d, py))
    def coupe(argv, env):
        if argv[1] == 'clone': (Path(argv[-1]) / '.git').mkdir(parents=True)
        return types.SimpleNamespace(returncode=1)
    with pytest.raises(SystemExit): installe.installe('uika', 'depot', lance=coupe)
    assert not d.exists()                                                       # rien qui passe pour une installation à la main
    d.mkdir(); (d / '.git').mkdir(); (d / '.git' / installe.MARQUE).write_text('')
    with pytest.raises(SystemExit): installe.installe('uika', 'env', lance=lambda a, env: types.SimpleNamespace(returncode=1))
    assert {x['cle']: x['action'] for x in installe.dependances('uika')}['env'] == 'Installer'
    installe.installe('uika', 'env', lance=lambda a, env: types.SimpleNamespace(returncode=0))     # on peut relancer
    (d / 'venv/reste').write_text(''); py.parent.mkdir(parents=True, exist_ok=True); py.write_text('')
    installe.installe('uika', 'env', lance=lambda a, env: types.SimpleNamespace(returncode=0))     # réinstaller
    assert not (d / 'venv/reste').exists() and (d / 'venv' / installe.MARQUE).is_file()


def test_integrite_generation_externe_publiee(tmp_path):
    import generations as g
    identifiant = 'a' * 32
    D = tmp_path / 'splats/generations/facelift' / identifiant
    (D / 'sortie').mkdir(parents=True)
    (D / 'sortie/avatar.ply').write_bytes(b'original')
    g.manifeste(D, 'facelift', {}, {}, {}, recursif=True)
    actif = tmp_path / 'splats/externe/facelift'
    moteurs.publie(actif, D, {'moteur': 'facelift', 'etat': 'fini'})
    assert g.verifier_generation(D, 'facelift', identifiant)['integrite'] == 'verifiee'
    (actif / 'sortie/avatar.ply').write_bytes(b'corrupt')
    assert g.verifier_generation(D, 'facelift', identifiant)['integrite'] == 'alteree'
    (actif / 'sortie/avatar.ply').write_bytes(b'original')
    (actif / 'run.json').write_text(json.dumps({'moteur': 'facelift', 'generation': 'b' * 32}))
    assert g.verifier_generation(D, 'facelift', identifiant)['integrite'] == 'alteree'


def test_purge_protege_reference_inter_moteurs(tmp_path, monkeypatch):
    import generations as g
    monkeypatch.setattr(g, 'GARDE', 0)
    racine = tmp_path / 'splats/generations'
    ids = [f'{i:032x}' for i in range(1, 5)]
    for identifiant in ids:
        D = racine / 'sharp' / identifiant
        D.mkdir(parents=True)
        g.manifeste(D, 'sharp', {}, {}, {})
    (racine / 'sharp' / ids[0] / 'protection.json').write_text('{}')
    actif = tmp_path / 'splats/externe/sharp'
    actif.mkdir(parents=True)
    (actif / 'run.json').write_text(json.dumps({'generation': ids[1]}))
    fusion = racine / 'hybride' / ('f' * 32)
    fusion.mkdir(parents=True)
    g.manifeste(fusion, 'hybride', {}, {}, {}, parents=[{'moteur': 'sharp', 'generation': ids[2]}])
    assert g.purge(racine / 'sharp') == [ids[3]]
    assert all((racine / 'sharp' / identifiant).is_dir() for identifiant in ids[:3])


def test_graphe_generations(tmp_path):
    import generations as g
    a, b = 'a' * 32, 'b' * 32
    A, B = tmp_path / 'sharp' / a, tmp_path / 'hybride' / b
    A.mkdir(parents=True); B.mkdir(parents=True)
    ref = {'moteur': 'sharp', 'generation': a}
    g.manifeste(A, 'sharp', {}, {}, {})
    g.manifeste(B, 'hybride', {}, {}, {}, parents=[ref])
    assert g.graphe(tmp_path)['ordre'] == [('sharp', a), ('hybride', b)]
    g.manifeste(A, 'sharp', {}, {}, {}, parents=[{'moteur': 'hybride', 'generation': b}])
    with pytest.raises(ValueError, match='cycle'):
        g.graphe(tmp_path)
    g.manifeste(A, 'sharp', {}, {}, {}, parents=[{'moteur': 'sapiens', 'generation': 'c' * 32}])
    with pytest.raises(ValueError, match='absente'):
        g.graphe(tmp_path)
    g.manifeste(A, 'sharp', {}, {}, {})
    g.manifeste(B, 'hybride', {}, {}, {}, parents=[ref, ref])
    with pytest.raises(ValueError, match='dupliquee'):
        g.graphe(tmp_path)


def test_sapiens_cale_en_bloc_par_defaut():
    o = splats_choix.options('sapiens', None)
    assert all(o[k] for k in ('affiner', 'contredit', 'couleur', 'miroir', 'normales', 'fentes')) and not o['definition']
    assert not splats_choix.options('sapiens1', None)['caler'] and not splats_choix.options('sharp', None)['caler']      # le calage point par point dechire


def test_une_seule_version_de_sapiens_est_faite(tmp_path):
    SP = tmp_path / 'splats'; SP.mkdir(); (SP / 'tete_sapiens.ply').write_bytes(b'x')
    fait = lambda: {x['cle'] for x in splats_choix.etat(tmp_path) if x['fait']}
    (SP / 'choix.json').write_text(json.dumps({'sapiens': {'caler': True}})); assert fait() == {'sapiens1'}      # tete d'avant le calage en bloc
    (SP / 'choix.json').write_text(json.dumps({'sapiens': splats_choix.options('sapiens', None), 'sapiens1': None})); assert fait() == {'sapiens'}
    moteurs.garde(tmp_path, 'sapiens1', {'pas': 1}); assert fait() == {'sapiens'}                                  # changer un reglage ne change pas ce qui a ete calcule


def test_notes_oubliees_quand_la_methode_est_refaite(tmp_path):
    SP = tmp_path / 'splats'; SP.mkdir(); (tmp_path / 'controle').mkdir(); p = SP / 'tete_sharp.ply'; p.write_bytes(b'x'); os.utime(p, (1000, 1000))
    j = tmp_path / 'controle/methodes.json'; j.write_text(json.dumps({'SHARP': {'a': {'cle': 'sharp', 'identite': .9}, 'b': {'cle': 'sharp', 'identite': .5}}}))
    assert splats_choix.notes(tmp_path) == {'sharp': {'face': .9, 'autres': .5}}
    os.utime(j, (500, 500)); assert splats_choix.notes(tmp_path) == {}


def test_python_trouve_sans_le_lanceur_py(tmp_path, monkeypatch):
    import installe
    p = tmp_path / 'Python310/python.exe'; p.parent.mkdir(); p.write_bytes(b''); monkeypatch.setenv('ProgramFiles', str(tmp_path)); monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'x'))
    monkeypatch.setattr(installe.shutil, 'which', lambda n: 'py' if n == 'py' else None); monkeypatch.setattr(installe, 'sortie_de', lambda *a: None)      # « py » present, mais il ne connait pas cette version
    assert installe.python_de('3.10') == [str(p)] and installe.python_de('3.9') is None


def test_safehair_prend_les_poids_poses_a_cote(tmp_path, monkeypatch):
    """parsing et landmarker locaux : rien a telecharger au lancement"""
    (tmp_path / 'checkpoints/parsing').mkdir(parents=True); (tmp_path / 'checkpoints/face_landmarker.task').write_bytes(b'x')
    monkeypatch.setitem(moteurs.CH, 'SAFEHAIR', tmp_path.as_posix()); monkeypatch.setattr(moteurs, 'config', lambda: {'installations': {}})
    a = moteurs.commandes('safehair', moteurs.valeurs('safehair'), 'e', 's')[0][1]
    assert a[a.index('--parsing_model') + 1].endswith('checkpoints/parsing') and a[a.index('--landmarker') + 1].endswith('face_landmarker.task')


def test_dossier_engines_et_reglages_relatifs(tmp_path, monkeypatch):
    import chemins
    monkeypatch.setattr(chemins, 'RAC', tmp_path.as_posix()); (tmp_path / 'Ancien/venv').mkdir(parents=True)
    assert chemins.moteur('Ancien') == tmp_path.as_posix() + '/Ancien'                       # pas encore range
    (tmp_path / 'Engines/Ancien').mkdir(parents=True)
    assert chemins.moteur('Ancien/code') == tmp_path.as_posix() + '/Engines/Ancien/code'
    assert chemins.moteur('Absent') == tmp_path.as_posix() + '/Engines/Absent'
    p = tmp_path.as_posix() + '/Engines/Ancien/venv/Scripts/python.exe'
    assert chemins.relatif(p) == 'Engines/Ancien/venv/Scripts/python.exe' and chemins.absolu(chemins.relatif(p)) == p
    assert chemins.absolu('') == '' and chemins.relatif('/ailleurs/x') == '/ailleurs/x'
    monkeypatch.setattr(moteurs, 'CONFIG', tmp_path / 'moteurs_local.json')
    moteurs.regle_installation('uvfacefusion', '', p)
    assert moteurs.config()['installations']['uvfacefusion'] == {'python': 'Engines/Ancien/venv/Scripts/python.exe'}
    assert moteurs.installation('uvfacefusion')[1].as_posix() == p

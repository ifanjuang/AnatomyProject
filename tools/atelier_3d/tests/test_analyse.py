"""analyse, nuages libres, splats sans mesh, deja calcule (sans GPU)"""
import importlib, json
from pathlib import Path
import numpy as np, pytest
from test_moteur_creation import at                                        # racine d'essai : aucun outil installe n'est necessaire


@pytest.fixture(autouse=True)
def modules(at): globals().update(atelier=at, **{m: importlib.import_module(m) for m in ('analyse', 'deja', 'moteurs', 'nuage_libre', 'sam3_local', 'splats_choix', 'splats_seuls')})


def nuage(f, X, n=400):
    from plyfile import PlyData, PlyElement
    v = np.zeros(len(X), [(c, 'f4') for c in ('x', 'y', 'z', 'opacity', 'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3', 'f_dc_0', 'f_dc_1', 'f_dc_2')]); v['x'], v['y'], v['z'] = X.T; v['opacity'] = 4; v['rot_0'] = 1
    for i in range(3): v[f'scale_{i}'] = np.log(.01)
    f.parent.mkdir(parents=True, exist_ok=True); PlyData([PlyElement.describe(v, 'vertex')]).write(str(f))


def test_nuage_libre_mis_debout_et_a_taille(tmp_path):
    X = np.random.default_rng(0).uniform([-1, -.4, -3], [1, .4, 3], (4000, 3))      # un corps couche le long de z, 6 de long
    nuage(tmp_path / 'splats/externe/lhmpp/sortie/corps.ply', X); lis = lambda: np.fromfile(nuage_libre.affichage(tmp_path, 'lhmpp'), [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
    lis(); q = nuage_libre.tourne(tmp_path, 'lhmpp', 0); a = lis(); e = np.ptp(a['p'], 0)
    assert q == [1, 0, 0] and abs(e[1] - 1.7) < .05 and abs(a['p'][:, 1].max() - .14) < .03 and abs(a['s'].max() - .01 * 1.7 / 6) < 2e-4
    for _ in range(3): q = nuage_libre.tourne(tmp_path, 'lhmpp', 0)
    assert q == [0, 0, 0]
    for axe in (0, 1, 2, 1, 0): q = nuage_libre.tourne(tmp_path, 'lhmpp', axe)
    assert np.allclose(abs(np.linalg.det(nuage_libre.matrice(q))), 1)
    with pytest.raises(ValueError): nuage_libre.tourne(tmp_path, 'sharp', 0)


def test_un_maillage_ply_n_est_pas_un_nuage(tmp_path):
    f = tmp_path / 'splats/externe/disco4d/sortie/m.ply'; f.parent.mkdir(parents=True); f.write_bytes(b'ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n')
    assert nuage_libre.trouve(tmp_path, 'disco4d') is None and nuage_libre.trouve(tmp_path, 'pshuman') is None


def test_tous_les_moteurs_a_nuage_sont_cote_splats():
    for m in nuage_libre.SORTIES: assert moteurs.MOTEURS[m]['externe'], m
    assert {m for m in moteurs.MOTEURS if 'splats' in moteurs.MOTEURS[m]['sorties'].lower() and moteurs.MOTEURS[m]['externe']} <= set(nuage_libre.SORTIES)


def test_environnement_vide_dit_non_installe(tmp_path):
    py = tmp_path / 'venv/Scripts/python.exe'; py.parent.mkdir(parents=True); py.touch(); (tmp_path / 'venv/pyvenv.cfg').touch(); sp = tmp_path / 'venv/Lib/site-packages'; (sp / 'pip').mkdir(parents=True)
    assert moteurs.environnement_vide(py); (sp / 'numpy').mkdir(); assert not moteurs.environnement_vide(py)


def test_moteurs_demandes_a_la_creation():
    d = splats_choix.demandes
    assert d({'splats_moteur': 'avatar', 'splats_plus': 'sharp_natif,sharp,avatar,inconnu'}) == ['avatar', 'sharp_natif'] and d({'splats_moteur': 'non'}) == [] and d({'avatar_photo': True}) == ['avatar']
    assert d({'splats_moteur': 'sapiens', 'splats_plus': 'sapiens1,match'}) == ['sapiens', 'match']      # meme fichier : un seul des deux
    assert atelier.valide({'splats_plus': 'match,faux,sharp,sharp_natif'})['splats_plus'] == 'sharp_natif,match'


def test_splats_sans_mesh_reconnus(tmp_path):
    (tmp_path / 'reglages.json').write_text(json.dumps({'forme': 'aucune'})); assert not splats_seuls.est_seul(tmp_path)
    nuage(tmp_path / 'splats/tete_sharp.ply', np.random.rand(10, 3)); assert splats_seuls.est_seul(tmp_path)


def test_masques_relies_d_une_image_a_l_autre():
    g = lambda x, mot='a': {'mot': mot, 'petit': np.pad(np.ones((10, 10), bool), ((0, 30), (x, 30 - x)))}; n = [0]
    a = analyse.relie([], [g(0), g(20)], n); L = [g(23), g(4), g(0, 'b')]; b = analyse.relie(a, L, n); assert [o['id'] for o in L] == [1, 0, 2]
    b = analyse.relie(b, [], n); b = analyse.relie(b, [], n); L = [g(4)]; analyse.relie(b, L, n); assert L[0]['id'] == 0      # cache deux images
    for _ in range(9): b = analyse.relie(b, [], n)
    L = [g(4)]; analyse.relie(b, L, n); assert L[0]['id'] == 3


def test_demande_d_analyse_bornee():
    v = analyse.valide({'moteurs': ['zones', 'sam3', 'faux'], 'mots': ['hair ', '', 'a;b'], 'ips': 999, 'duree': '', 'taille': 9e9}); assert v['moteurs'] == ['sam3', 'zones'] and v['mots'] == ['hair', 'ab'] and v['ips'] == 60 and v['duree'] == 10 and v['taille'] == 4096
    for j in ({}, {'moteurs': ['sam3'], 'mots': [';']}):
        with pytest.raises(ValueError): analyse.valide(j)


def test_video_ecrite_puis_relue(tmp_path):
    pytest.importorskip('av'); A = [np.full((65, 81, 3), 20 * i, np.uint8) for i in range(10)]; analyse.ecrit_video(tmp_path / 'v.mp4', A, 5); L = analyse.lit_video(tmp_path / 'v.mp4', 0, 1, 5, 4096)
    assert 5 <= len(L) <= 6 and L[0][1].size == (80, 64) and abs(L[1][0] - .2) < .02
    with pytest.raises(ValueError): analyse.lit_video(tmp_path / 'v.mp4', 50, 1, 5, 512)


def test_noms_des_couches_de_sam3():
    n = sam3_local.nom
    assert n('transformer.decoder.layers.2.norm1.weight') == 'detr_decoder.layers.2.vision_cross_attn_layer_norm.weight' and n('transformer.decoder.bbox_embed.layers.2.bias') == 'detr_decoder.box_head.layer3.bias'
    E = sam3_local.traduit({'backbone.vision_backbone.trunk.blocks.0.attn.qkv.bias': np.arange(6)}, set()) if hasattr(np.ndarray, 'chunk') else None; assert E is None or len(E) == 3


def test_deja_calcule(tmp_path):
    R = tmp_path / 'x'; d = R / 'travail/9F-bake-uv-x-multi-20261216/p1'; d.mkdir(parents=True); (d / 'cam.npz').touch(); assert deja.inachevees(tmp_path, {'y'}) == ['x'] and deja.inachevees(tmp_path, {'x'}) == [] and not deja.liste(R)['pret_splats']
    h, w = 40, 30; np.savez(d / 'sapiens_raw_0.npz', points=np.ones((h, w, 3), np.float32), normales=np.ones((h, w, 3), np.float16), alpha=np.ones((h, w), np.float32), seg=np.ones((h, w), np.uint8), rgb=np.zeros((h, w, 3), np.uint8), crop_xy=[0, 0])
    r = deja.liste(R); assert r['pret_splats'] and len(r['images']) == 1 and r['images'][0]['url'].startswith('/deja/x/travail/_deja/p1.jpg')
    assert deja.permis('travail/_deja/p1.jpg') and not deja.permis('reglages.json') and not deja.permis('travail/_deja/../../reglages.json')


def test_photos_retrouvees_apres_un_arret(tmp_path):
    R, d = tmp_path / 'x', tmp_path / 'depot'; (R / 'travail/_tmp').mkdir(parents=True); d.mkdir(); p, q = tmp_path / 'a.png', d / 'b.png'; p.touch(); q.touch()
    assert [Path(x['chemin']).name for x in deja.photos(R, d)] == ['b.png']
    (R / 'travail/_tmp/FLAME.json').write_text(json.dumps({'v': {'photo': str(p)}, 'w': {'photo': 'absente.png'}})); assert [Path(x['chemin']).name for x in deja.photos(R, d)] == ['a.png']
    (d / 'photos.json').write_text(json.dumps([{'chemin': str(q), 'role': 'Corps'}])); assert deja.photos(R, d) == [{'chemin': str(q), 'role': 'Corps'}]


def test_reglages_par_moteur_a_la_creation():
    v = atelier.valide({'splats_reglages': {'facelift': {'step_2D': 75, 'seed': 4}, 'sharp': {}, 'faux': {'x': 1}}})['splats_reglages']; assert v == {'facelift': {'step_2D': 75}}
    c = splats_choix.commande_creation; assert json.loads(c('t', 'facelift', {'splats_reglages': v})[-1]) == {'step_2D': 75} and c('t', 'sharp', {'splats_reglages': v})[-1] == 'sharp' and json.loads(c('t', 'sharp', {'splats_reglages': {'sharp': {'marge': .3}}})[-1]) == {'marge': .3}
    with pytest.raises(ValueError): atelier.valide({'splats_reglages': {'facelift': {'step_2D': 9999}}})
    assert atelier.valide(atelier.options({}))['splats_reglages'] == {}


def test_masque_compte_une_seule_fois():
    a, b = np.zeros((9, 9), bool), np.zeros((9, 9), bool); a[:5] = True; b[5:] = True; f = lambda m, s, w='eye': {'mot': w, 'score': s, 'masque': m}
    assert [o['score'] for o in analyse.sans_doubles([f(a, .6), f(a, .9), f(b, .5), f(a, .4, 'face')])] == [.9, .5, .4]


def test_sorties_mesh_en_plus():
    assert atelier.valide({'mesh_plus': 'pshuman,faux,faceanything'})['mesh_plus'] == 'faceanything,pshuman' and splats_choix.mesh_demandes({}) == []
    assert set(splats_choix.MESH_PLUS) & set(splats_choix.A_LA_CREATION) == set(splats_choix.formes_libres.SORTIES) and all(m['parametres'] for m in splats_choix.mesh_plus())


def test_rbsm_video_partagee(tmp_path, monkeypatch):
    tmp_path = tmp_path / "sortie"
    tmp_path.mkdir()
    rbsm = analyse.rbsm
    appels = []
    def simule(m, script, *args):
        appels.append(script)
        if script.endswith('pick_2d_landmarks.py'):
            from PIL import Image
            args[0].mkdir()
            Image.new('RGB', (240, 240)).save(args[0] / '01.png')
            np.savetxt(args[0].parent / '01_landmarks.txt', np.arange(12).reshape(6, 2)*16, delimiter=',')
        if script.endswith('align_and_prune.py'):
            nuage(args[0] / 'aligned_landmarks_3d.ply', np.arange(18).reshape(6, 3))
        if script == 'reconstruct.py':
            assert args[args.index('--voxel_resolution') + 1] == 384
            points = args[args.index('--landmarks') + 1]
            if m == 'irbsm':
                assert '--metrical' not in args
                np.testing.assert_equal(np.loadtxt(points, delimiter=','), np.arange(12).reshape(4, 3))
                raise RuntimeError('échec global')
            assert points.name == 'aligned_landmarks_3d.ply'
            assert '--metrical' in args and args[args.index('--nipple_to_nipple_dist') + 1] == 180
            (args[args.index('--output_dir') + 1] / 'scaled_aligned_landmarks_3d.ply.ply').touch()
            (args[args.index('--output_dir') + 1] / 'reconstruction.ply').touch()
        if script.endswith('colorize_mesh.py'):
            assert (args[0] / 'scaled_aligned_landmarks_3d.ply').exists()
            (args[0] / 'reconstruction.ply').write_text(
                'ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\n'
                'property uchar red\nproperty uchar green\nproperty uchar blue\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0 255 0 0\n1 0 0 0 255 0\n0 1 0 0 0 255\n3 0 1 2\n')
    monkeypatch.setattr(rbsm, 'execute', simule)
    a = analyse.Analyse(analyse.valide({'moteurs': ['irbsm', 'lirbsm'], 'resolutionRbsm': 384, 'metrique': True, 'distanceMm': 180, 'colorise': True}), tmp_path)
    with pytest.raises(ValueError, match='vidéo'): a.source(0, Path('photo.jpg'))
    global_, local = a.source(0, Path('test.mp4'))
    assert appels.count('video_to_3d/run_sfm.py') == 1
    assert 'échec global' in global_['erreur']
    assert local.get('maillage') and (tmp_path / local['donnees'][0]).is_file(), local
    assert '180 mm' in local['info'] and 'colorisé' in local['info']
    from PIL import Image
    with Image.open(tmp_path / local['reperes']) as image:
        assert image.getpixel((32, 48)) == (255, 205, 56)
    assert len(list(tmp_path.iterdir())) == 2


def test_rbsm_annulation(tmp_path, monkeypatch):
    tmp_path = tmp_path / "sortie"
    tmp_path.mkdir()
    monkeypatch.setattr(analyse.rbsm, 'execute', lambda *args: None)
    a = analyse.Analyse(analyse.valide({'moteurs': ['lirbsm']}), tmp_path)
    assert 'annulée' in a.source(0, Path('test.mp4'))[0]['erreur']
    assert not list(tmp_path.iterdir())


def test_reglages_rbsm():
    j = {'moteurs': ['lirbsm'], 'metrique': True}
    assert analyse.valide(j)['resolutionRbsm'] == 256
    assert analyse.valide(j)['distanceMm'] == 0
    with pytest.raises(ValueError): analyse.valide(dict(j, resolutionRbsm=4096))
    with pytest.raises(ValueError): analyse.valide(dict(j, distanceMm=-1))
    assert not analyse.valide(dict(j, moteurs=['irbsm']))['metrique']

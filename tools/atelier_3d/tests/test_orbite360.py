"""Orbite 360 : cadrage, vues gardees, fond retire, commandes. Sans carte graphique ni modele."""
import json, sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import comfy_local, moteurs, orbite360 as o, splats_choix


def test_le_cadre_reste_carre_et_dans_la_photo():
    for l, h, x, y in ((1000, 1500, 500, 400), (1000, 1500, 60, 80), (400, 300, 390, 290)):
        L = np.array([[x - 80, y - 100], [x + 80, y + 100]], float); x0, y0, c = o.cadre(L, l, h)
        assert 0 <= x0 and 0 <= y0 and x0 + c <= l and y0 + c <= h and c <= 600


def test_les_vues_gardees_font_le_tour_sans_doubler_la_premiere():
    F = o.choisies(124, 20); assert len(set(F)) == 20 and F[0] == 0 and F[-1] < 120 and np.ptp(np.diff(F)) <= 1


def test_un_splat_sur_le_fond_est_compte_un_splat_cache_ou_hors_cadre_non():
    K = np.array([[100., 0, 50], [0, 100, 50], [0, 0, 1]]); C = {0: (np.eye(4), K)}; m = np.zeros((100, 100), np.uint8); m[30:70, 30:70] = 255
    X = np.array([[0, 0, 1], [.4, 0, 1], [3, 0, 1], [0, 0, -1.]]); n, vu = o.dehors(X, C, [0], [m]); assert n.tolist() == [0, 1, 0, 0] and vu.tolist() == [1, 0, 0, 0]


def test_nettoyage_garde_ce_qui_touche_la_personne():
    """vu sur le fond dans 3 vues sur 8 : garde s'il touche le noyau, retire s'il flotte a cote"""
    K = np.array([[100, 0, 100], [0, 100, 100], [0, 0, 1.]]); C = {i: (np.eye(4), K) for i in range(8)}; F = list(range(8)); M = np.zeros((8, 200, 200), np.uint8); M[:, 50:150, 50:150] = 255; M[:3, :, 120:] = 0
    N = np.c_[np.random.default_rng(0).uniform(-.4, .1, (4000, 2)), np.ones(4000)]; bord = [.321, 0, 1.]; g = o.gardes(np.r_[N, [[.1, 0, 1.], bord, [.9, 0, 1.]]], C, F, M)
    assert g[:4000].all() and g[4000] and not g[4001] and not g[4002]


def test_cameras_relues_dans_le_bon_sens():
    E = np.eye(4); E[:3, 3] = 1, 2, 3; C = o.cameras({'extrinsics': [{'camera_id': '7', 'matrix': E.tolist()}], 'intrinsics': [{'camera_id': '7', 'matrix': np.eye(3).tolist()}]})
    assert np.allclose(C[7][0] @ [1, 2, 3, 1], [0, 0, 0, 1])


def test_etapes_avec_et_sans_maillage(tmp_path):
    v = moteurs.valeurs('orbite360')
    for forme, fin in (('aucune', 'redresse'), ('gnm', 'pose')):
        R = tmp_path / forme; R.mkdir(); (R / 'reglages.json').write_text(json.dumps({'forme': forme}), encoding='utf-8'); C = moteurs.commandes('orbite360', v, 'e', 's', R)
        assert [n for n, *_ in C] == ['tour généré (H3)', 'détourage', 'splats (InfiniSplat v3)', 'fond retiré', 'pose'] and fin in C[-1][1] and 'garde-tour' not in C[3][1]
        C = moteurs.commandes('orbite360', {**v, 'entrainer': True}, 'e', 's', R); assert C[4][0] == 'entraînement' and C[4][1][-2].endswith('entraine_tour.py') and 'garde-tour' in C[3][1] and C[-1][0] == 'pose'
    assert set(moteurs.POSEURS) == set(moteurs.POSES) and 'orbite360' in splats_choix.A_LA_CREATION


def test_modele_range_dans_un_sous_dossier(tmp_path, monkeypatch):
    monkeypatch.setattr(comfy_local, 'racines', lambda: [tmp_path]); monkeypatch.setattr(comfy_local, '_TROUVES', {}); monkeypatch.setattr(comfy_local, 'absents', lambda: [])
    f = o.MODELES['loras']; p = tmp_path / 'loras/a' / f; p.parent.mkdir(parents=True); assert any(f in x for x in o.manque())
    p.write_bytes(b'x'); assert Path(comfy_local.cherche('loras', f)) == Path('a') / f and not any(f in x for x in o.manque())
    p.unlink(); assert comfy_local.cherche('loras', f) is None


def test_le_graphe_prend_les_reglages():
    g = o.graphe({'seed': 9, 'etapes': 12, 'force': .8}, 'p.png', {d: d for d in o.MODELES}); assert g['10']['inputs']['steps'] == 12 and g['7']['inputs']['noise_seed'] == 9 and g['6']['inputs']['strength_model'] == .8 and g['5']['inputs']['length'] == 124 and g['5']['inputs']['width'] == 800


def test_cameras_du_tour_entier():
    """tour de 40 images dont 8 connues : les autres tombent sur le cercle ; la photo n'est jamais une image gardee"""
    import entraine_tour as e
    def cam(a): R = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]]); W = np.eye(4); W[:3, :3] = R; W[:3, 3] = R @ [0, 0, -3]; return np.linalg.inv(W)
    V = e.chemin({f: (cam(2 * np.pi * f / 40), np.eye(3)) for f in range(0, 40, 5)}, 40); assert max(np.abs(V[i] - cam(2 * np.pi * i / 40)).max() for i in range(40)) < .02
    a, j = e.partage(123); assert 0 in a and not set(a) & set(j) and len(a) + len(j) == 123 and len(j) == 15


def test_consigne_place_chaque_photo_a_son_angle():
    s = o.consigne([293., 180.], True); L = [x for x in s.splitlines() if x.startswith('At ')]; assert len(L) == 6 and 'All 6 milestones' in s and 'grey seamless' in s and 'weather' not in s.split('detailed_description')[1].split('No articulation')[0]
    assert [int(x.split('frame ')[1].split(')')[0]) for x in L] == [0, 41, 62, 82, 100, 123] and '<Picture 3>' in L[2] and '<Picture 2>' in L[4] and '<Picture 1>, <Picture 2>, <Picture 3>. Its' in s
    assert o.consigne([], False) == o.TEXTE
    g = o.graphe({'seed': 1, 'etapes': 20, 'force': 1., 'gris': True}, 'p.png', {d: d for d in o.MODELES}, None, [(293., 'a.png'), (180., 'b.png')]); assert g['5']['inputs']['ref_images.ref_image_2'] == ['21', 0] and g['21']['inputs']['image'] == 'b.png'


def test_photos_gardees_les_plus_de_profil():
    L = [(5., 'face'), (47., 'a'), (67., 'b'), (-70., 'c'), (60., 'd')]; assert [x[1] for x in o.choix_refs(L, 3)] == ['c', 'b', 'a'] and [x[1] for x in o.choix_refs(L, 1)] == ['c'] and not o.choix_refs([(12., 'x')], 3)


def test_recadre_et_contour():
    from PIL import Image
    w = np.array([[40., 20.], [60., 80.]]); im = o.recadre(Image.new('RGB', (100, 100), (200, 0, 0)), w, 3., 300); a = np.asarray(im); assert im.size == (300, 300) and tuple(a[0, 0]) == (128,) * 3 and a[150, 150, 0] > 190
    m = np.zeros((100, 100), bool); m[30:, 20:60] = True; b = np.full((100, 100, 3), 128, np.uint8); b[m] = 40; assert o.contour_suivi(Image.fromarray(b), m) == 1. and o.contour_suivi(Image.fromarray(b), m[:, ::-1]) < .7
    v = np.zeros((478, 3)); v[10, 1], v[152, 1] = 100, 300; Q = o.tete_de_face(v, 400, 400); assert abs(np.linalg.norm(Q[10] - Q[152]) - .18) < 1e-6


def test_reference_ramenee_a_la_teinte_de_la_face():
    from PIL import Image
    w = np.array([[10., 10.], [90., 10.], [90., 90.], [10., 90.]]); a, b = Image.new('RGB', (100, 100), (200, 160, 140)), Image.new('RGB', (100, 100), (220, 140, 100))
    assert np.abs(np.asarray(o.accorde(b, w, o.peau(a, w)))[50, 50].astype(int) - (200, 160, 140)).max() <= 1


def test_visage_lu_au_dos(monkeypatch):
    import photos_outils
    monkeypatch.setattr(photos_outils, 'visages', lambda I: [['v'] if i == 'x' else [] for i in I]); A = [k * 3. for k in range(120)]; I = ['x'] + ['.'] * 119
    assert o.visage_au_dos(I, A) == []; I[60] = 'x'; k = [i for i, a in enumerate(A) if abs((a + 180) % 360 - 180) > 115][::3]; I[k[4]] = 'x'; assert k[4] in o.visage_au_dos(I, A)

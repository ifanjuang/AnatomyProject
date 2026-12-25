"""Splats sans maillage, focale en mm, coins des yeux qui suivent les paupieres."""
import json, sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import facelift_tete, focale_exif, moteurs, splats_seuls


def personne(tmp_path, forme='aucune', ply=True):
    R = tmp_path / 'essai'; (R / 'splats').mkdir(parents=True)
    (R / 'reglages.json').write_text(json.dumps({'forme': forme, 'principale': 'p1', 'vues': {'p1': 'a.png'}}), encoding='utf-8')
    if ply: (R / 'splats' / 'tete_facelift.ply').write_bytes(b'ply')
    return R


def test_scene_sans_maillage(tmp_path):
    R = personne(tmp_path); s = splats_seuls.scene(R, 'essai')
    assert splats_seuls.est_seul(R) and s['seul'] and s['vues'] == [] and s['couches'][0]['ply'] == '/tetes/essai/splats/tete_facelift.ply'
    e = R / 'splats/externe/facelift/sortie'; e.mkdir(parents=True); (e / 'tete_facelift.splat').write_bytes(b'')
    assert splats_seuls.scene(R, 'essai')['couches'][0]['url'].startswith('/tetes/essai/splats/externe/facelift/sortie/tete_facelift.splat')


@pytest.mark.parametrize('forme, ply', [('gnm', True), ('aucune', False)])
def test_ni_tete_avec_maillage_ni_calcul_arrete(tmp_path, forme, ply): assert not splats_seuls.est_seul(personne(tmp_path, forme, ply))


def test_facelift_sans_tete_ne_demande_ni_masque_ni_pose(tmp_path):
    v = moteurs.valeurs('facelift', {}); etapes = lambda R: [n for n, *_ in moteurs.commandes('facelift', v, 'e', 's', R)]
    assert etapes(personne(tmp_path)) == ['facelift', 'pose droite']
    assert etapes(personne(tmp_path / 'b', 'gnm')) == ['detourage', 'facelift', 'pose sur la tete']


def test_nuage_remis_droit_et_a_l_echelle():
    L = np.full((478, 3), np.nan); a = np.radians(20); T = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    for i, p in zip((*facelift_tete.YEUX, facelift_tete.BOUCHE), ([-1, -1, 5], [1, -1, 5], [0, 1, 5])): L[i] = T @ p
    s, Q, t = facelift_tete.droit(L); P = lambda i: s * Q @ L[i[0]] + t; d, g, b = P(facelift_tete.YEUX[0]), P(facelift_tete.YEUX[1]), P(facelift_tete.BOUCHE)
    assert np.isclose(np.linalg.det(Q), 1) and np.allclose(g - d, [.063, 0, 0], atol=1e-9)
    assert np.allclose(d[1], -b[1]) and d[1] > 0 and np.allclose(Q @ [0, 0, -1], [0, 0, 1])      # yeux en haut, visage vers l'avant
    with pytest.raises(ValueError): facelift_tete.droit(np.full((478, 3), np.nan))


def test_focale_en_mm_convertie_en_plein_format():
    s = (4608, 3456); px = 90 / 43.27 * 5760
    for v in ('45mm*2', '90mm', '90', '90,0 mm'): assert np.isclose(focale_exif.en_pixels(v, s), px)
    assert focale_exif.en_pixels('16200', s) == 16200 and focale_exif.en_mm('16200', s) == '121.7mm'      # anciennes saisies en pixels
    assert focale_exif.en_mm('exif', s) == 'exif'
    for v in ('abc', '3mm', '0', '45mm*0'):
        with pytest.raises(ValueError): focale_exif.en_pixels(v, s)


def test_capteur_deduit_de_l_exif(tmp_path):
    from PIL import Image
    im = Image.new('RGB', (600, 400)); e = Image.Exif(); x = e.get_ifd(0x8769)
    x.update({0x920A: 50.0, 0xA002: 600, 0xA003: 400, 0xA20E: 600 / 23.6 * 25.4, 0xA20F: 400 / 15.7 * 25.4, 0xA210: 2}); im.save(tmp_path / 'a.jpg', exif=e)
    o = focale_exif.optique(tmp_path / 'a.jpg'); assert o['mm'] == 50 and np.isclose(o['facteur'], 1.53, atol=.01) and np.isclose(o['f35'], 76.3, atol=.3)


def test_la_caroncule_suit_le_coin_et_l_iris_reste():
    import ast
    src = (Path(__file__).resolve().parents[1] / 'tete' / 'expressions.py').read_text(encoding='utf-8'); f = next(n for n in ast.parse(src).body if getattr(n, 'name', '') == 'suit_coins'); g = {'np': np}; exec(ast.unparse(f), g)
    c = np.array([.03, 0, 0]); C = np.array([[.045, 0, 0], [.013, 0, 0]]); d = np.array([[0, .001, 0], [.002, 0, .001]]); P = np.array([[.045, 0, 0], [.013, 0, 0], [.030, 0, 0], [.036, .003, 0]])
    a = g['suit_coins'](P, C, d, c); assert np.allclose(a[:2], d) and np.allclose(a[2:], 0)


def test_relancer_facelift_sans_maillage(tmp_path):
    import verif; R = personne(tmp_path)
    assert verif.entrees(R, 'facelift', {}) == ([], [])
    assert 'étape Photos' in verif.entrees(R, 'sapiens', {})[0][0] and 'pas encore calculée' in verif.entrees(personne(tmp_path / 'b', 'gnm'), 'facelift', {})[0][0]

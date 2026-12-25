"""Peau du corps raccordee au cou a l'export, et generations conservees remises a l'ecran."""
import json, os, sys, time
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import corps_accord, generations, moteurs, splats_choix


def test_raccord_peau_seulement_et_selon_la_distance():
    V = np.array([[0, 0, 0], [.01, 0, 0], [.01, .001, 0], [0, .5, 0], [.01, .5, 0], [.01, .501, 0]], float); F = np.array([[0, 1, 2], [3, 4, 5]])
    UV = np.array([[0, 0], [1, 0], [0, .45], [0, .55], [1, 1], [0, 1]], np.float32); im = np.full((256, 256, 3), (200, 150, 130), np.uint8); im[:, 200:] = 128
    r = corps_accord.applique(im, V, F, UV, V[:3], np.array([[1, 1, 1], [1.3, 1.3, 1.3]]))
    assert abs(int(r[20, 20, 0]) - 200) <= 1 and r[230, 20, 0] > 215 and (r[:, 200:] == 128).all()
    assert corps_accord.gains({'pres': [1, 1, 1], 'loin': [1, 1, 1]}) is None and corps_accord.gains({'pres': [1, 1], 'loin': 'x'}) is None and corps_accord.gains({}) is None
    assert corps_accord.gains({'pres': [1, 1, 1], 'loin': [99, 1, 1]})[1, 0] == 2.5


def _generation(R, m, i, contenu, sources):
    D = R / 'splats/generations' / m / (i * 32); D.mkdir(parents=True)
    for n in ('tete_sharp.ply',): (D / n).write_bytes(contenu)
    generations.manifeste(D, m, {'marge': .3}, sources, {}); return D


def test_reprendre_une_generation(tmp_path):
    R = tmp_path / 'tete'; (R / 'studio').mkdir(parents=True); cam = R / 'cam.npz'; cam.write_bytes(b'cam'); src = {k: {'chemin': str(cam), **generations.empreinte(cam)} for k in ('camera', 'forme', 'reglages')}
    a = _generation(R, 'sharp', 'a', b'ancien', src); _generation(R, 'sharp', 'b', b'nouveau', src); (R / 'splats/tete_sharp.ply').write_bytes(b'nouveau'); (R / 'studio/tete_sharp.splat').write_bytes(b'x')
    assert splats_choix.reprendre(R, 'sharp', 'a' * 32) == {'marge': .3}
    assert (R / 'splats/tete_sharp.ply').read_bytes() == b'ancien' and not (R / 'studio/tete_sharp.splat').exists() and (a / 'tete_sharp.ply').exists()
    assert [g['id'][0] for g in splats_choix.generations(R, 'sharp') if g['affichee']] == ['a']
    for mauvais in ('../x', 'c' * 32, None):
        with pytest.raises(ValueError): splats_choix.reprendre(R, 'sharp', mauvais)
    cam.write_bytes(b'refaite')
    with pytest.raises(ValueError, match='recalcul'): splats_choix.reprendre(R, 'sharp', 'b' * 32)


def test_generation_abimee_refusee(tmp_path):
    R = tmp_path / 'tete'; (R / 'splats').mkdir(parents=True); D = _generation(R, 'sharp', 'a', b'bon', {}); (D / 'tete_sharp.ply').write_bytes(b'abime')
    with pytest.raises(ValueError, match='modifi'): splats_choix.reprendre(R, 'sharp', 'a' * 32)
    assert not (R / 'splats/tete_sharp.ply').exists()


def test_reprendre_facelift(tmp_path):
    R = tmp_path / 'tete'; actif = R / 'splats/externe/facelift'
    for i, c in (('a', b'un'), ('b', b'deux')):
        S = R / 'splats/generations/facelift' / (i * 32); (S / 'sortie').mkdir(parents=True); (S / 'sortie/tete_facelift.ply').write_bytes(c); run = {'moteur': 'facelift', 'valeurs': {}, 'etat': 'fini'}; (S / 'run.json').write_text(json.dumps(run))
        generations.manifeste(S, 'facelift', {}, {}, {}, recursif=True); moteurs.publie(actif, S, run); time.sleep(.01)
    assert [(g['id'][0], g['affichee']) for g in moteurs.generations(R, 'facelift')] == [('b', True), ('a', False)]
    splats_choix.reprendre(R, 'facelift', 'a' * 32)
    assert (R / 'splats/tete_facelift.ply').read_bytes() == b'un' and moteurs.dernier(R, 'facelift')['generation'] == 'a' * 32
    splats_choix.reprendre(R, 'facelift', 'b' * 32); assert (R / 'splats/tete_facelift.ply').read_bytes() == b'deux'

"""Cartes de cheveux -> meches, sur des bandes synthetiques."""
import sys
from pathlib import Path

import numpy as np

T = Path(__file__).resolve().parents[1] / 'tete'
sys.path.insert(0, str(T))
import coiffure  # noqa: E402
import coiffure_daz as d  # noqa: E402


def bandes_obj(chemin, sens=1):
    """deux bandes de 6 rangs et 2 quads de large, tombant de y = 100 ; sens retourne l'ordre des sommets"""
    V, F = [], []
    for x0 in (0, 50):
        base = len(V)
        V += [(x0 + 10 * c, 100 - 20 * r, 0) for r in (range(6) if sens > 0 else range(5, -1, -1)) for c in range(3)]
        for r in range(5):
            for c in range(2):
                a = base + 3 * r + c
                F.append((a, a + 1, a + 4, a + 3))
    chemin.write_text(''.join(f'v {x} {y} {z}\n' for x, y, z in V) + ''.join('f ' + ' '.join(str(i + 1) for i in f) + '\n' for f in F) + 'f 1 2 3\n')
    return chemin


def test_meches_racine_cote_crane(tmp_path):
    crane = np.array([[x, 105.0, 0] for x in range(0, 80, 5)])
    for sens in (1, -1):
        V, Q, ignores = d.lire_quads(bandes_obj(tmp_path / f'c{sens}.obj', sens))
        grilles = d.bandes(Q)
        assert ignores == 1 and len(grilles) == 2 and sorted(grilles[0].shape) == [3, 6]
        P = d.meches(V, grilles, crane, total=40)
        assert P.shape == (40, 100, 3)
        assert np.allclose(P[:, 0, 1], 100) and np.allclose(P[:, -1, 1], 0)     # racine en haut, pointe en bas
        assert 0 <= P[:, :, 0].min() and P[:, :, 0].max() <= 70


def test_fichier_relu_par_la_bibliotheque(tmp_path):
    P = np.random.default_rng(0).uniform(-100, 100, (5, 100, 3))
    d.ecrire_usc(tmp_path / 's.data', P)
    assert np.abs(coiffure.lire_usc(tmp_path / 's.data') - P).max() < .2       # float32


def test_import_dans_la_bibliotheque(tmp_path, monkeypatch):
    """de l'OBJ a la vignette et a l'index, avec un faux crane"""
    import json
    import pytest
    pytest.importorskip('cv2')
    usc, vig = tmp_path / 'usc', tmp_path / 'vignettes'
    usc.mkdir()
    mm = np.array([[x, y, z] for x in (-80, 80) for y in (90, 110) for z in (-80, 80)], float)
    V = mm / 1000 + coiffure.DECALAGE
    (usc / 'head_model.obj').write_text(''.join(f'v {x} {y} {z}\n' for x, y, z in V) + 'f 1 2 4\nf 1 4 3\n')
    monkeypatch.setattr(coiffure, 'USC', usc)
    monkeypatch.setattr(coiffure, 'VIG', vig)
    obj = bandes_obj(tmp_path / 'c.obj')
    d.principal([str(obj), '--meches', '40'])
    d.principal([str(obj), '--meches', '40'])                     # second import : nouveau numero, l'index garde les deux
    assert [e['id'] for e in json.loads((vig / 'index.json').read_text())] in (['900001', '900002'], ['900002', '900001'])
    assert (vig / '900001.jpg').is_file() and len(coiffure.lire_usc(usc / 'strands900001.data')) == 40

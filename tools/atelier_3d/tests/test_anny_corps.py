"""Corps Anny : bornes, installation simulee, raccord a la tete sur un faux corps (ni Anny ni torch ici)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

T = Path(__file__).resolve().parents[1] / 'tete'
sys.path.insert(0, str(T))
import anny_corps as a  # noqa: E402


def test_curseurs_bornes_et_adultes_seulement():
    p = a.phenotypes({'anny_age': 0, 'anny_genre': 7})
    assert p['age'] == .77 and p['gender'] == 1.5 and p['muscle'] == .5 and len(p) == 11      # jamais sous 18 ans
    assert abs(a.phenotypes({'anny_age': 64})['age'] - .83) < 1e-9 and a.phenotypes({'anny_age': 41})['age'] > .77
    config = json.loads((T / 'config.json').read_text(encoding='utf-8'))
    assert all(config[k] == d for k, (_, _, _, d) in a.CURSEURS.items())
    js = (T / 'atelier.js').read_text(encoding='utf-8')
    assert all(f"'{k}'" in js for k in a.CURSEURS) and "['anny_age', 'Âge', 25, 18, 110, 1, ' ans']" in js
    assert all(f"'{k}'" in js for k in a.VISAGE)
    assert a.reglages({'anny_nez_bosse': 3, 'anny_age': 2}) == {'anny_nez_bosse': 1, 'anny_age': 18}
    with pytest.raises(ValueError):
        a.reglages({'autre': 1})


def test_installation_marquee_seulement_si_tout_passe(tmp_path, monkeypatch):
    monkeypatch.setattr(a, 'ENV', tmp_path / 'venv')
    monkeypatch.setattr(a, 'MARQUE', tmp_path / 'venv' / 'atelier-installe')
    with pytest.raises(SystemExit):
        a.installer(lambda c: SimpleNamespace(returncode=1))
    assert not a.MARQUE.exists()
    vus = []
    a.installer(lambda c: vus.append(c) or SimpleNamespace(returncode=0))
    assert a.MARQUE.is_file() and len(vus) == 3 and all('==' in x for x in a.TORCH + a.PAQUETS)


def test_raccord_retire_la_tete_et_centre_sur_le_visage(tmp_path):
    pytest.importorskip('PIL')
    pytest.importorskip('cv2')
    V = np.array([[0, 0, 0], [.1, 0, 0], [0, .1, 0], [0, 1.6, 0], [.1, 1.6, 0], [0, 1.7, 0]], float)
    np.savez(tmp_path / 'corps_anny.npz', V=V, T=np.array([[0, 1, 2], [3, 4, 5]]), UVt=np.zeros((2, 3, 2)), cou=1.4, origine=np.array([0, 1.62, .1]))
    a.raccord(tmp_path, tmp_path / 'corps')
    assert json.loads((tmp_path / 'corps' / 'corps.json').read_text())['moteur'] == 'anny'
    import mesures
    P = mesures.positions_glb(tmp_path / 'corps' / 'corps.glb')
    assert len(P) == 3 and np.allclose(P[:, 2], -.1)      # seul le triangle du bas reste, deplace

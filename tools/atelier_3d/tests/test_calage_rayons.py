"""focale des points et relief au moment d'eloigner un visage, sans carte graphique ni fichier FLAME"""
import sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); import calage_rayons as C


def carte(f, z0, n=240):
    """visage lisse vu par une camera de focale f a la distance z0"""
    y, x = np.mgrid[:n, :n] - n / 2; L = z0 / f; z = z0 - .03 * np.exp(-((x * L) ** 2 + (y * L) ** 2) / .0006) + 4 * ((x * L) ** 2 + (y * L) ** 2)
    return np.stack([x / f * z, y / f * z, z], -1)


@pytest.fixture
def tete(monkeypatch):
    P = carte(1000., 1.); y, x = np.mgrid[20:220:6, 20:220:6]; t = C.TeteFlame(P[y, x].reshape(-1, 3), np.stack([x, y], -1).reshape(-1, 2).astype(float)); monkeypatch.setattr(C, 'masques', lambda: {'face': np.arange(x.size)}); return t


def test_focale_retrouvee_dans_les_points():
    P = carte(500., .5); assert abs(C.focale_points(P, np.ones(P.shape[:2], bool)) - 500) < 1 and C.focale_points(P, np.zeros(P.shape[:2], bool)) is None


def test_eloigner_un_visage_ne_l_etire_pas(tete):
    """le meme visage, devine avec une focale deux fois plus courte : place deux fois plus loin, son nez garde sa longueur"""
    P = carte(500., .5); y, x = np.mgrid[30:210:2, 30:210:2]; u = np.stack([x, y], -1).reshape(-1, 2).astype(float); z = P[y, x, 2].ravel(); c = C.caler(tete, u, z, focale=C.focale_points(P, np.ones(P.shape[:2], bool)) / 1000)
    vrai = carte(1000., 1.)[y, x, 2].ravel(); assert np.abs(c['z'] - vrai).max() < .002 and abs(c['relief'] - 1) < .05


def test_relief_lu_malgre_l_inclinaison(tete):
    y, x = np.mgrid[30:210:2, 30:210:2]; u = np.stack([x, y], -1).reshape(-1, 2).astype(float); z = carte(1000., 1.)[y, x, 2].ravel()
    assert abs(C.relief(tete, u, 1.5 * z + 1e-4 * u[:, 0]) - 1.5) < .03 and C.relief(tete, u, z, np.zeros(len(u), bool)) is None

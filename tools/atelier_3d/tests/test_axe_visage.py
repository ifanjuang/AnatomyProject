"""Axe du visage : axes directs et d'equerre, point de l'image remis au bon endroit en 3D."""
import sys
from pathlib import Path
import pytest
np = pytest.importorskip('numpy')
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import axe_visage as a


def test_cadre():
    r = a.cadre((.03, .04, .01), (-.03, .03, .01), (0, .1, 0), (0, -.08, 0)); M = np.array([r[k] for k in 'xyz'])
    assert np.allclose(M @ M.T, np.eye(3)) and np.linalg.det(M) > .99 and np.allclose(r['centre'], (0, .035, .01))
    assert np.allclose(r['y'], (0, 1, 0)) and abs(r['hauteur'] - .18) < 1e-9 and r['x'][0] > .99


@pytest.mark.parametrize('tour', (0, -35, 70))
def test_aller_retour(tour):
    M, K = a.camera(np.array([.1, .2, .3]), .4, tour); P = np.array([.14, .25, .33]); c = M[:3, :3] @ P + M[:3, 3]; p = K @ c / c[2]
    assert c[2] > 0 and np.allclose(a.releve(p[:2], c[2], M, K), P)
    haut = M[:3, :3] @ (P + [0, .01, 0]) + M[:3, 3]; assert haut[1] < c[1]      # le haut du monde est en haut de l'image

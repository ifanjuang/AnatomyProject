import ast, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import tours_hauteur as h


def anneau(c, r=2., n=24):
    W = np.tile(np.eye(4), (n, 1, 1))
    for M, a in zip(W, np.linspace(0, 2 * np.pi, n, endpoint=False)): f = np.array([np.sin(a), 0, np.cos(a)]); M[:3, :3] = np.stack([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], f], 1); M[:3, 3] = c - r * f
    return np.linalg.inv(W)


def test_camera_levee_garde_centre_et_distance():
    c = np.array([.1, .2, .3]); V = anneau(c); assert np.allclose(h.centre(V), c)
    for d in (30, -60):
        X = h.leve(V, d); assert np.allclose(np.linalg.inv(X)[:, 1, 3], .2 - 2 * np.sin(np.radians(d))) and np.allclose((X @ np.r_[c, 1])[:, :3], [0, 0, 2])      # y vers le bas : plus haut = plus petit


def test_magenta_seulement_sur_la_personne():
    im = np.full((100, 100, 3), 90, np.uint8); a = np.zeros((100, 100)); a[20:80, 20:80] = 1; vu = np.ones((100, 100), bool); vu[:50] = False; o, p = h.peint(im, vu, a); assert tuple(o[30, 50]) == h.MAGENTA and tuple(o[70, 50]) == tuple(o[5, 50]) == (90,) * 3 and .4 < p < .6


def test_graphe_et_source():
    g = h.graphe(dict.fromkeys(('diffusion_models', 'text_encoders', 'vae', 'crossview', 'turbo'), 'x')); assert g['5']['inputs']['prompt'] == 'crossview' and g['5']['inputs']['length'] % 17 == 5 and all(v[0] in g for x in g.values() for v in x['inputs'].values() if isinstance(v, list))
    ast.parse(h.source('t', [30, -30]))

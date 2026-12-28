"""Racines des meches : posees sur la peau apres le calage du contour, pointes inchangees. Donnees simulees."""
import ast
from pathlib import Path
import pytest
np = pytest.importorskip('numpy'); cKDTree = pytest.importorskip('scipy.spatial').cKDTree


def test_racines_sur_la_peau():
    s = (Path(__file__).parents[1] / 'tete/meches3d.py').read_text(encoding='utf-8'); f = next(n for n in ast.parse(s).body if getattr(n, 'name', '') == 'replanter')      # le module demande les fichiers FLAME
    e = dict(np=np, cKDTree=cKDTree); exec(compile(ast.Module([f], []), 'meches3d', 'exec'), e)
    g = np.random.default_rng(0); n = lambda x: x / np.linalg.norm(x, axis=1, keepdims=True); S = n(g.normal(size=(200000, 3))) * .1
    d = n(g.normal(size=(300, 3))); l = np.linspace(0, .2, 40)[None, :, None]; ecart = g.uniform(-.004, .01, (300, 1)); P = (d * (.1 + ecart))[:, None] + d[:, None] * l
    Q, v = e['replanter'](P, S, .0006, .03)
    assert abs(np.linalg.norm(Q[:, 0], axis=1) - .0994).max() < 3e-4 and abs(v - abs(ecart[:, 0] + .0006)).max() < 1e-3
    assert abs(Q[:, -1] - P[:, -1]).max() < 1e-6 and (np.diff(np.linalg.norm(Q, axis=2), axis=1) > 0).all()

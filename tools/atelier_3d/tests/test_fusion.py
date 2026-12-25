"""fusion et adaptation de deux nuages, sans carte graphique : la vue est simulee"""
import sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); import splats_fusion as F
N_, K = 200, np.array([[400., 0, 100], [0, 400, 100], [0, 0, 1]])


def nuage(bosse, coul):
    y, x = np.mgrid[10:190, 10:190].reshape(2, -1).astype(float); z = .5 - bosse * np.exp(-((x - 100) ** 2 + (y - 100) ** 2) / 800); n = len(x)
    return {'P': np.stack([(x - 100) / 400 * z, (y - 100) / 400 * z, z], 1), 'c': np.full((n, 3), coul), 'o': np.ones(n), 's': np.full((n, 3), .001), 'q': np.tile([1., 0, 0, 0], (n, 1))}


def vue(N):
    p = np.rint(N['P'][:, :2] / N['P'][:, 2:] * 400 + 100).astype(int); c = np.zeros((N_, N_, 3)); z = np.zeros((N_, N_)); a = np.zeros((N_, N_)); c[p[:, 1], p[:, 0]] = N['c']; z[p[:, 1], p[:, 0]] = N['P'][:, 2]; a[p[:, 1], p[:, 0]] = 1; return c, z, a


def poids(): W = np.zeros((N_, N_)); W[40:160, 40:160] = 1; return W


def test_adapter_garde_les_points_et_prend_la_forme():
    B, V = nuage(0, .5), nuage(.006, .5); R, st = F.adapte(B, V, poids(), K, vue, {'glisser': False}); m = np.hypot(*(B['P'][:, :2].T)) < .01; loin = np.abs(B['P'][:, 0]) > .1
    assert len(R['P']) == len(B['P']) and .0025 < (B['P'][m, 2] - R['P'][m, 2]).mean() < .0065 and np.allclose(R['P'][loin], B['P'][loin])


def test_dose_nulle_ne_bouge_rien():
    B, V = nuage(0, .5), nuage(.006, .5)
    with pytest.raises(ValueError): F.adapte(B, V, np.zeros((N_, N_)), K, vue, {})


def test_remplacer_met_le_visage_et_garde_le_tour():
    R, st = F.fusionne(nuage(0, .4), nuage(0, .6), poids(), K, vue, {'couleur': False}); d = np.hypot(*(R['P'][:, :2].T)) < .02
    assert np.allclose(R['c'][d & (R['o'] > .9)], .6) and st['base'] > 0 and st['visage'] > 0


def test_dose_par_zone():
    uv = np.array([[20., 20], [180, 20], [20, 180], [180, 180]]); f = np.array([[0, 1, 2], [1, 3, 2]]); w = {'nez': np.array([1., 0, 1, 0]), 'front': np.array([0, 1., 0, 1])}
    g = F.dose_zones(uv, f, {'nez': np.ones(4) * [1, .6, 1, .6], 'front': np.array([0, .4, 0, .4])}, {'nez': 0, 'front': 100}, N_, N_); assert g[100, 24] < .1 and .3 < g[100, 170] < .5 and np.all(F.dose_zones(uv, f, w, {'nez': 100}, N_, N_) == 1)

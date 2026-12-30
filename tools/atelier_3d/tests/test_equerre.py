"""axe du visage et lignes des yeux, du nez, de la bouche : une deformation d'ensemble est retrouvee, un trait de la personne est laisse"""
import sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); sys.path.insert(0, str(Path(__file__).parent)); from test_fusion import nuage
import equerre as Q, labo
N, K = 400, np.array([[1600., 0, 200], [0, 1600., 200], [0, 0, 1]])


def visage(tour=0., bosse=None, penche=0., tordu=0.):
    """visage simple a 1 m, 100 mm de haut : (profondeur, opacite, reperes) ; tour : tourne pour de vrai, sans se deformer"""
    y, x = (np.mgrid[:N, :N] - 200) / 1600; f = lambda x, y: 6 * x ** 2 + 3 * y ** 2 - .025 * np.exp(-(x ** 2 + y ** 2) / .0002) + (bosse(x, y) if bosse else 0)
    L = np.zeros((478, 2)); H = {'eyes': -.035, 'nose': .008, 'mouth': .03, 'cheeks': .005, 'chin': .042}
    for g, P in Q.PAIRES.items():
        for i, (a, b) in enumerate(P): L[a], L[b] = [(s * (.012 + .006 * i), H[g] + .001 * i) for s in (-1, 1)]
    L[list(Q.MILIEU)] = np.stack([np.zeros(18), np.linspace(-.05, .05, 18)], 1)
    t = np.radians(tour); xo = x / np.cos(t)
    for _ in range(30): xo = (x - np.sin(t) * f(xo, y)) / np.cos(t)
    z = 1 + np.cos(t) * f(xo, y) - np.sin(t) * xo + penche * x + tordu * x * y / Q.HAUT; X = np.cos(t) * L[:, 0] + np.sin(t) * f(*L.T)
    return z, np.ones((N, N)), np.stack([X * 1600 + 200, L[:, 1] * 1600 + 200], 1)


def lu(**k): z, a, R = visage(**k); return Q.lit(z, a, K, .625, R)


def test_deformation_retrouvee():
    e = lu(penche=.2); assert abs(e['penche'] - .2) < .03 and abs(e['tordu']) < .03 and Q.refus(e, 1.) is None and min(e['lignes'].values()) > .1
    e = lu(tordu=-.2); assert abs(e['tordu'] + .2) < .03 and abs(e['penche']) < .03 and Q.refus(e, 1.) is None


def test_un_visage_tourne_n_est_pas_un_visage_penche():
    e = lu(tour=12.); assert abs(e['penche']) < Q.NATUREL and abs(abs(e['tour_deg']) - 12) < 4 and 'natural' in Q.refus(e, 1.)
    assert 'turned too much' in Q.refus({**e, 'tour_deg': 25.}, 1.)


def test_un_trait_de_la_personne_est_laisse():
    e = lu(bosse=lambda x, y: .4 * x * np.exp(-(x ** 2 + (y - .008) ** 2) / .0003)); assert Q.refus(e, 1.)      # nez devie
    e = lu(bosse=lambda x, y: .3 * x * (y > .022)); assert Q.refus(e, 1.)      # sourire en coin


def test_etirement_d_abord_et_reperes_caches():
    e = lu(penche=.2); assert 'Whole face depth' in Q.refus(e, 1.5) and Q.lit(*visage()[:2], K, .625, None) is None
    z, a, R = visage(); a[:, 240:] = 0; assert 'not all visible' in Q.refus(Q.lit(z, a, K, .625, R), 1.)


def test_le_fix_garde_la_vue_de_la_photo_et_l_asymetrie_naturelle(tmp_path):
    M = nuage(.02, .4); g = {}; exec(labo.valide({'recette': 'equerre'})['code'], g); S = {'equerre_refus': np.array(''), 'equerre': np.array([.2, 0, .05, .05]), 'equerre_centre': np.array([0, 0, .5]), 'equerre_u': np.array([1., 0]), 'equerre_v': np.array([0, 1.])}
    F = g['corrige'](M, S, {}); uv = lambda n: n['P'][:, :2] / n['P'][:, 2:]; assert np.allclose(uv(F), uv(M)); q = np.abs(M['P'][:, 0]) < .03; p = np.polyfit(M['P'][q, 0], (F['P'] - M['P'])[q, 2], 1)[0]; assert abs(p + .15) < .02
    with pytest.raises(ValueError, match='natural'): g['corrige'](M, {**S, 'equerre_refus': np.array('within natural')}, {})

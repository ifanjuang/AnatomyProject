"""Calage sur l'image : retrouve un glissement le long de la peau, et refuse quand les photos n'ont rien en commun."""
import sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import calage_image as ci


def photo(graine, cote=300):
    y, x = np.mgrid[:cote, :cote]; u, v = (x - cote / 2) * .0005, (y - cote / 2) * .0005; z = 1 + 4 * (u ** 2 + v ** 2)
    P = np.stack([u * z, v * z, z], -1).reshape(-1, 3); n = np.c_[8 * P[:, 0], 8 * P[:, 1], -np.ones(len(P))]; n /= np.linalg.norm(n, axis=1, keepdims=True)
    t = ndi.gaussian_filter(np.random.default_rng(graine).standard_normal((cote, cote)), 4); t = .5 + .15 * t / t.std(); n_ = len(P)
    return dict(P=P, n=n, rgb=np.repeat(t.reshape(-1, 1), 3, 1), cl=np.full(n_, 3), face=np.ones(n_), mas=np.ones((cote, cote), bool), K=np.array([[2000., 0, 150], [0, 2000, 150], [0, 0, 1]]), org=(0, 0), R=np.eye(3), T=np.zeros(3), S=1.)


tout = lambda P: np.ones(len(P), bool)


def test_glissement_retrouve():
    A = photo(0); c = photo(0); r = Rotation.from_rotvec([0, .01, 0]).as_matrix(); o = A['P'].mean(0); c['P'] = (c['P'] - o) @ r + o + [.0015, -.001, 0]
    R, t, b = ci.cale(ci.Image(A, o), c, tout); avant, apres = (np.median(np.linalg.norm(P - A['P'], axis=1)) for P in (c['P'], c['P'] @ R + t))
    assert b['garde'] and avant > .0015 and apres < .0005


def test_photos_sans_rapport_refusees():
    A = photo(0); R, t, b = ci.cale(ci.Image(A, A['P'].mean(0)), photo(1), tout); assert R is None and not b['garde']

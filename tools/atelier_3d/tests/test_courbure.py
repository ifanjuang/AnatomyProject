"""courbure d'apres les normales : formes dont la reponse est connue"""
import sys
from pathlib import Path
import numpy as np, pytest
pytest.importorskip('cv2'); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import courbure as C

V, U = np.mgrid[-200:201, -200:201].astype(float)


def boule(r=150):
    k = np.hypot(U, V) < r; z = -np.sqrt(np.maximum(r ** 2 - U ** 2 - V ** 2, 0)); return np.dstack([U, V, z]) / r, k


def relief(zu, zv):
    n = np.dstack([zu, zv, -np.ones_like(zu)]); return n / np.linalg.norm(n, axis=-1, keepdims=True)


def test_boule_et_creux():
    N, k = boule(); H, a, b, _ = C.courbure(N, k, .8); m = np.hypot(U, V) < 110; attendu = C.taille(k) / 150
    assert abs(attendu - np.sqrt(np.pi)) < .01 and np.isfinite(H[m]).all()
    for x in (H, a, b): assert np.abs(x[m] - attendu).max() < .12 * attendu
    H = C.courbure(N * [-1, -1, 1], k, .8)[0]; assert np.abs(H[m] + attendu).max() < .12 * attendu      # le meme en creux


def test_cylindre_et_plan_incline():
    k = np.abs(U) < 150; N = np.dstack([U / 150, 0 * U, -np.sqrt(np.maximum(1 - (U / 150) ** 2, 0))]); _, a, b, _ = C.courbure(N, k, .8); m = (np.abs(U) < 90) & (np.abs(V) < 150); L = C.taille(k) / 150
    assert np.abs(a[m] - L).max() < .1 * L and np.abs(b[m]).max() < .1 * L
    for zu, zv in ((0, 0), (1, .5)): assert np.nanmax(np.abs(C.courbure(relief(zu + 0 * U, zv + 0 * U), np.ones(U.shape, bool))[0])) < 1e-3


def test_tourner_la_forme_ne_change_rien():
    """un ellipsoide tourne : le meme point de sa surface garde sa courbure"""
    H = []
    for t in (0, 25):
        c, s = np.cos(np.radians(t)), np.sin(np.radians(t)); R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]); Q = R @ np.diag([1 / 130 ** 2, 1 / 170 ** 2, 1 / 100 ** 2]) @ R.T
        b, d = Q[0, 2] * U + Q[1, 2] * V, Q[0, 0] * U ** 2 + 2 * Q[0, 1] * U * V + Q[1, 1] * V ** 2 - 1; e = b ** 2 - Q[2, 2] * d; k = e > 0
        n = np.dstack([U, V, (-b - np.sqrt(np.maximum(e, 0))) / Q[2, 2]]) @ Q; n /= np.linalg.norm(n, axis=-1, keepdims=True); x, y, _ = R @ [0, 0, -100]
        H.append(C.courbure(n, k, .8)[0][round(y) + 200, round(x) + 200] / C.taille(k))
    assert abs(H[0] - (100 / 130 ** 2 + 100 / 170 ** 2) / 2) < 3e-4 and abs(H[0] - H[1]) < 3e-4


def test_fond_et_bords_ne_faussent_pas():
    N, k = boule(); M = np.where(k[..., None], N, np.random.default_rng(0).normal(size=N.shape)); a, b = (C.courbure(x, k)[0] for x in (N, M)); m = np.hypot(U, V) < 130
    assert np.allclose(a[m], b[m], equal_nan=True) and np.isnan(a[~k]).all()


def test_cadrage_et_sorties():
    N, k = boule(); P, q = N[::2, ::2], k[::2, ::2]; a, b = C.courbure(N, k)[0], C.courbure(P, q)[0]; assert abs(a[200, 200] - b[100, 100]) < .05
    im = C.couleurs(np.full((*k.shape, 3), 128, np.uint8), a, C.borne([a])); assert im[200, 200, 0] > im[200, 200, 2] + 50 and im[0, 0].max() < 40
    assert C.ligne(a, 1)[0] > 95 and C.ligne(np.full((3, 3), np.nan)) == [''] * 5 and C.petit(a, 100).shape == (100, 100)

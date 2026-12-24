import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from daz_morph import closest_on_triangles, fit, place, transfer  # noqa: E402


def head(n, m, reshape=False):
    """ellipsoïde fermé aux pôles près ; reshape en change la forme sans changer les directions."""
    j, i = np.mgrid[0:m + 1, 0:n]
    t, a = .05 + (np.pi - .1) * j / m, 2 * np.pi * i / n
    d = np.stack([np.sin(t) * np.sin(a), np.cos(t), np.sin(t) * np.cos(a)], -1).reshape(-1, 3)
    k = np.ones(len(d))
    if reshape:  # menton avancé et crâne plus large
        k += .22 * np.exp(-((d - [0, -.7, .7]) ** 2).sum(1) / .15) + .12 * np.exp(-((d - [0, .8, -.6]) ** 2).sum(1) / .4)
    F = []
    for y in range(m):
        for x in range(n):
            p, q = y * n + x, y * n + (x + 1) % n
            F += [[p, p + n, q], [q, p + n, q + n]]
    return d * k[:, None] * [8, 10, 9], np.array(F)


def gap(points, V, F):
    """distance moyenne des points à la surface."""
    corners = V[F]
    near = cKDTree(corners.mean(1)).query(points, k=24)[1]
    return closest_on_triangles(points[:, None], corners[near])[1].min(1).mean()


def test_fit_closes_the_gap_between_two_shapes():
    V, F = head(60, 45)
    W, G = head(43, 31, reshape=True)
    fitted = fit(V, F, W, G)
    assert gap(V, W, G) > .15
    assert gap(fitted, W, G) < .2 * gap(V, W, G)


def test_split_seam_vertices_do_not_tear():
    V, F = head(40, 30)
    W, G = head(40, 30, reshape=True)
    split = V[F].reshape(-1, 3)  # chaque triangle a ses propres sommets
    faces = np.arange(len(split)).reshape(-1, 3)
    fitted = fit(split, faces, W, G)
    _, same = np.unique(split, axis=0, return_inverse=True)
    for k in range(3):
        low, high = np.full(same.max() + 1, np.inf), np.full(same.max() + 1, -np.inf)
        np.minimum.at(low, same.ravel(), fitted[:, k])
        np.maximum.at(high, same.ravel(), fitted[:, k])
        assert (high - low).max() < 1e-9


def test_open_border_does_not_pull_the_rest():
    V, F = head(48, 36)
    cut = F[(V[F][:, :, 1] > -4).all(1)]  # cible sans le bas
    fitted = fit(V, F, V, cut)
    assert np.abs(fitted - V)[V[:, 1] > -3].max() < .05
    assert np.abs(fitted - V).max() < 1.5


def test_adjustment_improves_correspondence_between_proportions():
    """tête plus large, plus plate et au nez plus haut : la paire « proportions » des mesures."""
    V, F = head(60, 45)
    B, G = head(43, 31)
    unit_of = lambda P: (P / [8, 10, 9]) / np.linalg.norm(P / [8, 10, 9], axis=1, keepdims=True)
    W = B * [1.12, 1.0, .9] + np.exp(-((unit_of(B) - [0, 0, 1]) ** 2).sum(1) / .1)[:, None] * [0, -1.2, .8]
    front = np.where(unit_of(B)[:, 2] > .1)[0]
    idx = np.r_[front[::len(front) // 9], [((unit_of(B) - d) ** 2).sum(1).argmin() for d in ([0, 1, 0], [-1, 0, 0], [1, 0, 0])]]
    pairs = np.c_[[((V - B[j]) ** 2).sum(1).argmin() for j in idx], idx]

    def error(placed):
        corners = placed[F]
        near = cKDTree(corners.mean(1)).query(W, k=24)[1]
        bary, dist = closest_on_triangles(W[:, None], corners[near])
        best, row = dist.argmin(1), np.arange(len(W))
        found = (bary[row, best][..., None] * V[F[near[row, best]]]).sum(1)
        return np.linalg.norm(found - B, axis=1).mean()

    plain = error(place(V, W, pairs)[0])
    adjusted = error(place(V, W, pairs, (F, G))[0])
    assert adjusted < .95 * plain and adjusted < .2


def test_morph_tools_accept_the_adjustment():
    V, F = head(40, 30)
    moved, weight = transfer(V, F, np.tile([0, 0, 1.0], (len(V), 1)), V, F, adjust=True)
    assert weight.min() == 1 and np.allclose(moved, [0, 0, 1])

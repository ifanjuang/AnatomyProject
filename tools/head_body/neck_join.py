"""Raccord d'une tête ajustée (FLAME ou GNM converti) sur un corps au repos, sans marche ni jour au cou.

Étapes, toutes dans le repère de la tête (x côté, y haut, z avant, mètres) :
1. `similarity` puis `fit_body_to_head` : échelle, rotation et place du corps à partir de quelques points
   communs (yeux, oreilles), affinées sur la surface du visage. Le corps reste debout : seule la tête penche.
2. `oblique_cut` : jointure oblique sous la mâchoire, la nuque plus haute que la gorge.
3. `hug_neck` : le cou du corps épouse le col de la tête au-dessus de la jointure, déformation lisse qui
   s'éteint vers les épaules (moindres carrés avec un laplacien).
4. `tuck_collar` : le col de la tête passe quelques millimètres sous la peau du corps, sous la jointure.
Rien n'est mesuré : tailles relatives à la tête, jamais d'anatomie inventée sous les habits.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)


def vertex_normals(V, F):
    t = V[F]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V)
    for k in range(3): np.add.at(N, F[:, k], fn)
    return unit(N)


def laplacian(F, n):
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)
    A = sparse.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr()
    return sparse.diags(np.ravel(A.sum(1))) - A


def similarity(P, Q):
    """s, R, t tels que s * P @ R + t approche Q (moindres carrés, sans miroir)."""
    a, b = P.mean(0), Q.mean(0); u, s, v = np.linalg.svd((P - a).T @ (Q - b)); d = np.diag([1, 1, np.sign(np.linalg.det(u @ v))])
    R = u @ d @ v; k = (s * np.diag(d)).sum() / ((P - a) ** 2).sum(); return k, R, b - k * a @ R


def fit_body_to_head(body_keys, head_keys, body_top, head_face, iters=40, keep=.45):
    """Similitude corps -> tête : départ sur les points communs, puis affinage sur la part la plus proche du visage."""
    s, R, t = similarity(body_keys, head_keys); tree = cKDTree(head_face)
    for _ in range(iters):
        d, j = tree.query(s * body_top @ R + t); g = d < np.quantile(d, keep); s, R, t = similarity(body_top[g], head_face[j[g]])
    return s, R, t, float(np.median(d[g]))


def oblique_cut(jaw_low_y, throat_z, drop=.014, slope=.5):
    """Fonction signée : > 0 au-dessus de la jointure (tête), < 0 dessous (corps). Nuque plus haute que la gorge."""
    return lambda P: P[:, 1] - (jaw_low_y - drop - slope * (P[:, 2] - throat_z))


def signed_gap(P, tree, Q, NQ, k=6):
    """Écart signé de P à la surface (Q, NQ) : moyenne pondérée des plans tangents voisins ; rend aussi la normale."""
    d, j = tree.query(P, k=k); w = 1 / (d + .002) ** 2; w /= w.sum(1, keepdims=True); n = unit((NQ[j] * w[..., None]).sum(1))
    return (((P[:, None] - Q[j]) * NQ[j]).sum(-1) * w).sum(1), n, d[:, 0]


def hug_neck(V, F, H, NH, cut, axis_dist, passes=6, inside=.005, reach=.04, radius=.13, smooth=.02):
    """Le cou du corps (V) vient sur la surface de la tête (H, normales NH) au-dessus de la jointure, un peu sous elle."""
    n = len(V); L = laplacian(F, n); V0 = V.copy(); tree = cKDTree(H)
    for _ in range(passes):
        c = cut(V); col = (axis_dist < radius) & (c > -.006) & (c < .05); sd, nn, d = signed_gap(V[col], tree, H, NH); ok = d < reach; i = np.where(col)[0][ok]
        target = -inside * np.clip((c[i] - .001) / .009, 0, 1); dv = np.zeros_like(V); dv[i] = V[i] + nn[ok] * (target - sd[ok])[:, None] - V0[i]
        w = np.full(n, 1e-6); w[i] = 3.; w[(c < -.11) | ((c < -.02) & (axis_dist > .16))] = 3.
        K = (sparse.diags(w) + smooth * L @ L + .0005 * L).tocsc(); V = V0 + np.stack([spsolve(K, w * dv[:, q]) for q in range(3)], 1)
    return V


def tuck_collar(H, V, NV, cut, passes=4, skin=.004, deep=.014):
    """Le col de la tête, sous la jointure, passe sous la peau du corps (skin mètres, puis deep plus bas)."""
    tree = cKDTree(V); c = cut(H); i = np.where(c < 0)[0]; Hn = H.copy()
    for _ in range(passes):
        sd, nn, _ = signed_gap(Hn[i], tree, V, NV)
        Hn[i] += nn * (-skin * np.clip(-c[i] / .010, 0, 1) - deep * np.clip((-c[i] - .015) / .03, 0, 1) - sd)[:, None]
    return Hn

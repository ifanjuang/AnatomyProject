"""Hauteur du menton calée sur plusieurs photos par un juge de repères indépendant du calage de la forme.

Le juge (par exemple un détecteur 68 points) donne le menton sur chaque photo. La 3D donne le même point
projeté avec la caméra de la photo. On mesure l'écart le long de l'axe yeux -> bouche de la photo, en part
de l'écart entre les yeux, puis on cherche un seul déplacement vertical du bas du visage, commun aux photos.

Garde-fous, dans l'ordre :
1. au moins deux photos lisibles (pas trop tournées) ;
2. les photos sont d'accord sur le sens de l'écart (consensus) et l'écart médian n'est pas négligeable ;
3. chaque photo cachée à tour de rôle doit être améliorée par la valeur tirée des autres.
Sinon le déplacement reste nul. Aucune valeur n'est métrique : le maillage est déplacé dans son propre repère.
"""
from __future__ import annotations

import numpy as np


def chin_weights(V, chin, lips_low_y, sigma_x=.030, neck=.025, depth=.045, frozen=None):
    """Part de chaque sommet (repère tête : x côté, y haut, z avant, en mètres) qui suit le menton.

    1 au menton, 0 à la hauteur du bas des lèvres et vers les angles de la mâchoire, s'éteint sous le menton.
    """
    V = np.asarray(V, float); chin = np.asarray(chin, float)
    t = np.clip((lips_low_y - V[:, 1]) / max(lips_low_y - chin[1], 1e-3), 0, 1); t = t * t * (3 - 2 * t)
    below = np.clip(1 - (chin[1] - V[:, 1]) / neck, 0, 1)
    w = t * np.where(V[:, 1] < chin[1], below, 1.) * np.exp(-V[:, 0] ** 2 / (2 * sigma_x ** 2))
    w[V[:, 2] < chin[2] - depth] = 0
    if frozen is not None: w[np.asarray(frozen)] = 0
    return w


def gap_percent(photo68, model_chin_px):
    """Écart photo - 3D du menton (point 8) le long de l'axe yeux -> bouche de la photo, en % de l'écart entre les yeux."""
    p = np.asarray(photo68, float); eyes = (p[36:42].mean(0) + p[42:48].mean(0)) / 2; mouth = p[48:68].mean(0)
    d = (mouth - eyes) / np.linalg.norm(mouth - eyes); iod = np.linalg.norm(p[36:42].mean(0) - p[42:48].mean(0))
    return float((p[8] - np.asarray(model_chin_px, float)) @ d / iod * 100)


def turn(photo68):
    """Rotation apparente de la tête : décalage du bout du nez par rapport au milieu des yeux, en écarts entre les yeux."""
    p = np.asarray(photo68, float); eyes = (p[36:42].mean(0) + p[42:48].mean(0)) / 2; iod = np.linalg.norm(p[36:42].mean(0) - p[42:48].mean(0))
    return float((p[30, 0] - eyes[0]) / iod)


def best_shift(gap_after, views, max_mm=6., step=.25):
    """Déplacement (mm, + = menton plus haut) qui minimise l'écart absolu médian des vues données.

    gap_after(view, h_mm) rend l'écart de la vue une fois le menton déplacé de h_mm.
    """
    hs = np.arange(-max_mm, max_mm + 1e-9, step)
    cost = [np.median([abs(gap_after(v, h)) for v in views]) for h in hs]
    return float(hs[int(np.argmin(cost))])


def decide(gap_after, views, agree=.67, min_gap=1.5, min_gain=.3, max_mm=6.):
    """Applique les trois garde-fous et rend (h_mm, rapport)."""
    g0 = {i: gap_after(v, 0.) for i, v in enumerate(views)}
    rep = {'gaps_before': g0, 'held_out': {}, 'reason': ''}
    if len(views) < 2: rep['reason'] = 'fewer than two readable photos'; return 0., rep
    med = float(np.median(list(g0.values()))); acc = float(np.mean([np.sign(g) == np.sign(med) for g in g0.values()])); rep['agreement'] = acc
    if acc < agree or abs(med) < min_gap: rep['reason'] = 'photos disagree or gap too small'; return 0., rep
    for i, v in enumerate(views):
        h = best_shift(gap_after, [w for j, w in enumerate(views) if j != i], max_mm)
        rep['held_out'][i] = {'shift_mm': h, 'before': abs(g0[i]), 'after': abs(gap_after(v, h))}
    gain = float(np.mean([r['after'] - r['before'] for r in rep['held_out'].values()]))
    rep['held_out_gain'] = gain
    if gain > -min_gain: rep['reason'] = 'hidden photo not improved'; return 0., rep
    return best_shift(gap_after, views, max_mm), rep

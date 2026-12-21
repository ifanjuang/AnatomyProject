"""Avancée du dos du nez lue sur le contour d'une photo de profil.

De face, la profondeur du nez ne se voit pas : seul un contour de côté la donne.
"""

import numpy as np


def advance_from_outline(mesh_edge, photo_edge, pixels_per_mm, minimum=0.5):
    """Avancée en mm à chaque niveau de l'arête ; NaN si le bord manque ou si la vue est trop de face."""
    scale = np.asarray(pixels_per_mm, float)
    gap = np.asarray(photo_edge, float) - np.asarray(mesh_edge, float)
    return np.where(scale > minimum, gap / np.maximum(scale, minimum), np.nan)


def smooth_ridge(advance, depth, strength=0.8, limit=6.0):
    """Lisse l'avancée (mm, de la racine à la pointe) sans marche à la racine.

    Le contour est peu sûr près des yeux : il y pèse moins et l'arête obtenue doit rester régulière.
    """
    advance, depth = np.asarray(advance, float), np.asarray(depth, float)
    count = len(advance)
    known = np.isfinite(advance)
    if count < 8 or advance.shape != depth.shape or known.sum() < 4:
        raise ValueError("il faut au moins 8 niveaux, dont 4 lisibles")
    target = np.clip(np.interp(np.arange(count), np.flatnonzero(known), advance[known]), -limit, limit)
    target[0] = 0
    trust = np.ones(count)
    trust[:5] = [50, 0.02, 0.05, 0.15, 0.5]
    trust[-2:] = [0.5, 0.25]
    bend = np.diff(np.eye(count), 2, axis=0)
    top = bend[:6] * np.sqrt(3.0)
    system = np.r_[np.diag(np.sqrt(trust)), top, bend * np.sqrt(1.5)]
    wanted = np.r_[target * np.sqrt(trust), -0.6 * top @ depth, np.zeros(count - 2)]
    return np.linalg.lstsq(system, wanted, rcond=None)[0] * strength

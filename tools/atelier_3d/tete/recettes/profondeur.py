"""Visage entier trop etire (ou trop plat) en profondeur : un seul nombre pour toute la tete, lu contre la tete ajustee sur la photo.
Vu de face, rien ne bouge : chaque point glisse sur son rayon. Aucune zone n'est tiree a part, donc ni pli ni dechirure, meme de trois quarts.
La tete ajustee est une estimation. force : 1 corrige tout l'etirement, 0.5 la moitie."""
import numpy as np


def corrige(N, S, r):
    e = float(S['etirement'])
    if not np.isfinite(e):
        raise ValueError('the relief cannot be compared with the fitted head on this photo')
    if .9 <= e <= 1.1:                                          # FaceLift et FlexAvatar sont entre 0,92 et 1,06
        raise ValueError(f'nothing to correct, the depth of the face is right ({e:.2f})')
    a, b, c = S['plan']                                         # l'inclinaison d'ensemble n'est pas corrigee
    x, y = (S['px'] / max(S['im_z'].shape)).T
    z, plan = N['P'][:, 2], a * x + b * y + c
    k = np.clip((plan + (z - plan) * (1 + (1 / e - 1) * float(r.get('force', 1)))) / z, .5, 1.5)
    return {**N, 'P': N['P'] * k[:, None], 's': N['s'] * k[:, None]}

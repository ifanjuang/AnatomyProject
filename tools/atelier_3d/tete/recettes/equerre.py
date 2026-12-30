"""Visage penche ou tordu en bloc dans sa profondeur, lu sur l'axe du visage et les lignes des yeux, du nez et de la bouche.
Seul ce qui depasse l'asymetrie naturelle est retire : nez devie, sourire en coin et machoire inegale restent. La vue de la photo ne change pas.
force : 1 retire tout l'exces, 0.5 la moitie."""
import numpy as np


def corrige(N, S, r):
    if str(S['equerre_refus']):
        raise ValueError(str(S['equerre_refus']))
    penche, tordu, naturel, haut = S['equerre']
    exces = lambda x: np.sign(x) * max(abs(x) - naturel, 0.) * float(r.get('force', 1))
    P = N['P']
    D = P - S['equerre_centre']
    borne = lambda x: .12 * np.tanh(x / .12)                    # au-dela du visage (epaules, cheveux longs), la correction ne grandit plus
    U, V = borne(D[:, :2] @ S['equerre_u']), borne(D[:, :2] @ S['equerre_v'])
    k = np.clip((P[:, 2] - exces(penche) * U - exces(tordu) * U * V / haut) / P[:, 2], .8, 1.25)
    return {**N, 'P': P * k[:, None], 's': N['s'] * k[:, None]}

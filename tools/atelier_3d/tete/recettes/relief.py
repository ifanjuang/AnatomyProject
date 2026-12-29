"""Profondeur du nez et des levres (menton : 1 pour l'ajouter, au risque d'un pli dessous) ramenee a celle de la tete ajustee sur la photo. Vu de face, rien ne bouge : chaque point glisse sur son rayon.
Une photo de face ne dit pas la vraie longueur du nez : tolerance_mm laisse l'ecart qui peut etre celui de la personne."""
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates


def corrige(N, S, r):
    if S['tourne_deg'] > 20:                                    # le flanc du nez est cache : le tirer sur le rayon le dechire
        raise ValueError(f'the photo is taken too far from the side ({float(S["tourne_deg"]):.0f} degrees), a front photo is needed')
    tol, mm = float(r.get('tolerance_mm', 3)) / 1000, float(S['px_mm'])
    z, guide, ok = S['im_z'].astype(float), S['im_guide'].astype(float), (S['im_a'] > .8) & np.isfinite(S['im_guide'])
    noms = [str(x) for x in S['noms']]
    dans = lambda *n: np.isin(S['im_zone'], [noms.index(x) for x in n])
    if ok.sum() < 1000:
        raise ValueError('too little of the face is visible to compare its relief')
    e = np.where(ok, z - guide, 0.)                             # negatif : le nuage sort trop vers la camera ; decalage et inclinaison deja retires
    def lisse(x, m, s):
        return gaussian_filter(x * m, s) / np.maximum(gaussian_filter(m.astype(float), s), 1e-3)
    zone = ok & dans('nose', 'lips', *(['chin'] if r.get('menton') else []))
    corr = np.zeros_like(z)
    for s in (8, 4):                                            # deux passes : le gros du volume, puis la pointe
        b = lisse(np.clip(e - corr, -.03, .03), ok, s / mm)
        corr = corr + np.sign(b) * np.maximum(np.abs(b) - tol / 2, 0)
    poids = gaussian_filter(zone.astype(float), 4 / mm)
    poids = np.clip(poids * 2, 0, 1)
    corr = corr * poids * poids * (3 - 2 * poids)
    if np.percentile(np.abs(lisse(e, ok, 3 / mm)[ok & dans('nose')]), 90) < .002 + tol:      # d'un moteur a l'autre, 1 a 4 mm : ce n'est pas un defaut
        raise ValueError('nothing to correct, the relief already follows the fitted head')
    ij = [S['px'][:, 1], S['px'][:, 0]]
    d = map_coordinates(corr, ij, order=1, mode='constant')
    d = d * np.clip((.03 - np.abs(N['P'][:, 2] - S['surface'])) / .015, 0, 1)      # seulement la peau vue, pas l'arriere du crane
    k = (N['P'][:, 2] - d) / N['P'][:, 2]
    return {**N, 'P': N['P'] * k[:, None], 's': N['s'] * k[:, None]}

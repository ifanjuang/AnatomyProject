# Writing a fix for the lab

A fix is one Python function. It receives a splat cloud in the camera of the photo and returns a corrected copy. It cannot open files, use the network or start a program; it is stopped after 120 s.

```python
def corrige(N, S, r):
    ...
    return {**N, "P": P, "s": s}
```

## N, the cloud (n points, metres)

| Key | Shape | Meaning |
|---|---|---|
| `P` | n × 3 | position: x right, y down, z away from the camera |
| `c` | n × 3 | colour, 0 to 1 |
| `o` | n | opacity, 0 to 1 |
| `s` | n × 3 | size along each axis |
| `q` | n × 4 | rotation (w, x, y, z) |

Return these five arrays, no other. The count may change, between 0.3 and 3 times the original.

## S, what the photo and the fitted head say

| Key | Meaning |
|---|---|
| `im_z`, `im_a`, `im_c` | depth, opacity and colour of the cloud seen from the photo |
| `im_photo` | the photo itself, when available |
| `im_guide` | depth of the head fitted on the photo, moved to the offset and tilt of the cloud; NaN outside. What remains is a difference in shape |
| `im_zone` | zone number per pixel, -1 outside; names in `noms` |
| `etirement`, `plan` | depth stretch of the whole face against the fitted head (1 is right, NaN when unreadable), and the tilted plane it is measured from |
| `equerre`, `equerre_u`, `equerre_v`, `equerre_centre`, `equerre_refus` | sideways lean and twist of the face depth, natural asymmetry, scale; directions along the eye line and the face axis; centre; reason not to correct, empty when the signal is clear |
| `px_mm` | pixels per millimetre |
| `K` | camera matrix |
| `tourne_deg` | angle between the face and the camera; above 20, one side of the nose is hidden |
| `px` | pixel of each point |
| `zone`, `gauche` | zone number of each point (front view, so points behind share it), and whether it is on the person's left |
| `surface` | depth of the visible surface at each point; compare with `P[:, 2]` to leave the back of the head alone |
| `tete` | points in the head's own axes: x to the person's left, y up, z forward |

`r` holds the settings, numbers only.

## Rules

- Allowed imports: `math`, `numpy`, `scipy.ndimage`, `scipy.spatial`, `scipy.interpolate`, `scipy.optimize`, `scipy.sparse`, `scipy.linalg`, `scipy.special`.
- To change depth without changing the front view, slide points along their ray: multiply both `P` and `s` by `new_z / z`.
- Fade every correction at the edge of its zone, about 4 mm, or a crease appears. `crease_mm` in the report shows it.
- Never tune a fix to one face. Express distances in millimetres and read them from the data.
- `raise ValueError("reason")` when there is nothing to correct or the photo does not suit: the result is "not applicable", not a failure.
- Look for one cause before pulling a zone. When nose, lips, chin and brows are all too far forward, the whole face is stretched: read `depth_stretch` and try `recette_profondeur` first.
- `face_axis` compares the eye, nose and mouth lines with the face axis. All three off the same way: the whole face leans (`recette_equerre`). Only one off: a smile or a real feature, leave it. Aim for likeness, never for symmetry.
- The fitted head is plausible, not exact. Keep a tolerance (3 mm) so that a real feature of the person is not erased.

## Example, shipped as `recette_relief`

```python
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
```

## Reading the report

| Measure | Usual |
|---|---|
| `nose_mm` against `nose_expected_mm` | within 4 mm for full-head engines; Sapiens2 alone was 11 to 15 mm too long |
| `depth_error_mm` | under 3 |
| `empty_pct`, `holes_pct` | under 5 |
| `colour_255` | under 10; more on hair |

The measures and `im_guide` use the same fitted head: a good number is not a proof. Look at the profile, and ask the user.

"""Lay one projected photo over a complete base texture without a visible seam.

The base is first brought to the light of the photo with a smooth colour ratio. The
ratio is measured where the photo is seen and carried past its border, then fades to
the median. A single global gain leaves patches wherever the light varies.
"""

import numpy as np
from scipy import ndimage as ndi


def clean_mask(seen, border):
    """Drop small islands and a border strip, where the projection grazes skin or hair."""
    labels, count = ndi.label(seen)
    if count:
        area = ndi.sum(seen, labels, range(1, count + 1))
        seen = np.isin(labels, 1 + np.flatnonzero(area > 0.1 * area.max()))
    return ndi.distance_transform_edt(np.pad(seen, 1))[1:-1, 1:-1] > border


def blend_photo(photo, seen, base, *, border=7, feather=28, reach=90, scales=(9, 22, 50)):
    """Return the blended texture. Images are ``(h, w, 3)`` in 0-255, distances in pixels."""
    photo, base = np.asarray(photo, float), np.asarray(base, float)
    seen = clean_mask(np.asarray(seen, bool), border)
    if not seen.any():
        return base
    ratio = np.clip(np.log((photo + 6) / (base + 6)), -1.2, 1.2)
    median = np.median(ratio[seen], axis=0)
    field, left = np.zeros_like(base), np.ones(seen.shape + (1,))
    for scale in scales:  # each wider scale fills what the finer one cannot see
        weight = ndi.gaussian_filter(seen.astype(float), scale)[..., None]
        value = ndi.gaussian_filter((ratio - median) * seen[..., None], (scale, scale, 0)) / np.maximum(weight, 1e-4)
        share = np.clip(weight / 0.25, 0, 1)
        field += value * share * left
        left = left * (1 - share)
    field /= np.maximum(1 - left, 1e-3)
    field *= np.exp(-((ndi.distance_transform_edt(~seen) / reach) ** 2))[..., None]
    lit = np.clip((base + 6) * np.exp(field + median) - 6, 0, 255)
    mix = np.clip(ndi.distance_transform_edt(seen) / feather, 0, 1)[..., None]
    mix = mix * mix * (3 - 2 * mix)
    return lit * (1 - mix) + photo * mix


def orient_faces(points, normals, faces):
    """Flip triangles seen from behind, as on a mirrored eye: a double-sided renderer would
    turn their normals over and draw them black under lights."""
    points, faces = np.asarray(points, float), np.asarray(faces, int)
    a, b, c = (points[faces[:, k]] for k in range(3))
    back = (np.cross(b - a, c - a) * np.asarray(normals)[faces].mean(1)).sum(1) < 0
    return np.where(back[:, None], faces[:, ::-1], faces)

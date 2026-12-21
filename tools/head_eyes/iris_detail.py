"""Iris detail, round pupil, white of the eye and projection on a smooth globe.

A portrait shows an iris a few dozen pixels wide: enough for its colour, not for its
fibres. The pattern drawn here is plausible and differs with the seed; it is not measured.
Images are linear RGB, square, centred on the iris. ``radius`` is the iris radius in pixels.
"""

from functools import lru_cache

import cv2
import numpy as np
from scipy import ndimage as ndi

ANGLES, RINGS, INNER = 3072, 640, 0.28
MARGIN = 128
PUPIL = 0.32
PUPIL_COLOUR = np.array([0.0035, 0.003, 0.003])


def _polar(shape, radius):
    y, x = np.mgrid[: shape[0], : shape[1]].astype(float)
    x, y = x - (shape[1] - 1) / 2, (shape[0] - 1) / 2 - y
    return np.hypot(x, y) / radius, np.arctan2(y, x) / (2 * np.pi) % 1


def _noise(rng, size, sigma):
    values = ndi.gaussian_filter1d(rng.normal(0, 1, size), sigma, mode="wrap")
    return values / np.abs(values).max()


@lru_cache(8)
def detail_map(seed):
    """Polar map (ring, angle): brightness factor, mean 1 on every ring."""
    rng = np.random.default_rng(seed)
    width = ANGLES + 4 * MARGIN
    collarette = 0.50 + 0.035 * _noise(rng, ANGLES, 60) + 0.022 * _noise(rng, ANGLES, 14)
    waves = [np.stack([_noise(rng, ANGLES, s) for _ in range(5)]) for s in (90, 25)]
    to_row = lambda r: (r - INNER) / (1 - INNER) * RINGS

    def fibre(image, angle, start, stop, level, thickness):
        radius = np.linspace(start, stop, 26)
        knot = np.clip((radius - INNER) / (1 - INNER) * 4, 0, 3.999)
        low, blend = knot.astype(int), knot % 1
        blend = blend * blend * (3 - 2 * blend)
        column = int(angle) % ANGLES
        shift = sum(size * (wave[low, column] * (1 - blend) + wave[low + 1, column] * blend)
                    for size, wave in zip((26, 9), waves))
        points = np.stack([angle + shift + MARGIN, to_row(radius)], 1)
        for turn in (-ANGLES, 0, ANGLES):
            line = np.round((points + [turn, 0]) * 16).astype(np.int32)
            cv2.polylines(image, [line], False, float(level), thickness, cv2.LINE_AA, 4)

    outer = np.zeros((RINGS, width), np.float32)
    for thickness, count, low, high in ((5, 150, 0.25, 0.55), (3, 330, 0.35, 0.8), (2, 520, 0.45, 1.0)):
        layer = np.zeros_like(outer)
        for angle in rng.uniform(0, ANGLES, count):
            fibre(layer, angle, collarette[int(angle)] - rng.uniform(0, 0.03),
                  rng.uniform(0.84, 1.02), rng.uniform(low, high), thickness)
        outer = np.maximum(outer * 0.92, layer)
    inner = np.zeros_like(outer)
    for angle in rng.uniform(0, ANGLES, 430):
        fibre(inner, angle, INNER, collarette[int(angle)], rng.uniform(0.35, 0.85), 2)

    keep = slice(MARGIN, MARGIN + ANGLES)
    rings = np.linspace(INNER, 1, RINGS)[:, None]
    inside = np.clip((collarette[None] - rings) / 0.02, 0, 1)
    height = outer[:, keep] * (1 - inside) + 0.75 * inner[:, keep] * inside
    height = ndi.gaussian_filter(height, (1.2, 0.6), mode=("nearest", "wrap"))
    height += 0.3 * np.exp(-(((rings - collarette[None]) / 0.014) ** 2))
    factor = 0.45 + height
    return (factor / factor.mean(1, keepdims=True)).astype(np.float32)


def add_fibres(image, radius, seed, strength=1.0):
    """Lay the pattern over an iris. Its mean colour is kept; the white is untouched."""
    image = np.asarray(image, float)
    r, turn = _polar(image.shape, radius)
    pattern = np.pad(detail_map(seed), ((0, 0), (0, 1)), mode="wrap")
    row = (np.clip(r, INNER, 1) - INNER) / (1 - INNER) * (RINGS - 1)
    factor = ndi.map_coordinates(pattern, [row, turn * ANGLES], order=1, mode="nearest")
    weight = np.clip((1.03 - r) / 0.05, 0, 1) * np.clip((r - 0.33) / 0.08, 0, 1)
    gain = 1 + (np.clip(factor, 0.3, 2.6) - 1) * 0.85 * strength * weight
    return np.clip(image * gain[..., None], 0, 1)


def round_pupil(image, radius, pupil=PUPIL):
    """Replace what the photo shows of the pupil by a centred disc.

    Around it, the iris colour is read further out on the same ray, so that a reflection
    or an off-centre pupil leaves no trace and a two-tone iris keeps its sides.
    """
    image = np.asarray(image, float)
    r, _ = _polar(image.shape, radius)
    y, x = np.mgrid[: image.shape[0], : image.shape[1]].astype(float)
    cy, cx = (image.shape[0] - 1) / 2, (image.shape[1] - 1) / 2
    scale = 0.60 / np.maximum(r, 1e-3)
    where = [(y - cy) * scale + cy, (x - cx) * scale + cx]
    smooth = [ndi.gaussian_filter(image[..., c], 0.05 * radius) for c in range(3)]
    ring = np.stack([ndi.map_coordinates(c, where, order=1, mode="nearest") for c in smooth], -1)
    blend = np.clip((0.66 - r) / 0.12, 0, 1)[..., None]
    result = image * (1 - blend) + ring * blend
    disc = np.clip((pupil + 0.035 - r) / 0.07, 0, 1)[..., None]
    disc = disc * disc * (3 - 2 * disc)
    return result * (1 - disc) + PUPIL_COLOUR * disc


def white_tint(photo_white, neutral_white):
    """Tint for the eye, mean 1, from the white seen in the photo, never on the blue side.

    A neutral white looks blue next to warm skin; so does a white measured in a cold shadow.
    """
    seen, neutral = (np.asarray(c, float) / np.mean(c) for c in (photo_white, neutral_white))
    tint = np.clip((seen / neutral) ** 0.8, 0.82, 1.18)
    tint = np.array([max(tint[0], 1.05), max(tint[1], 0.97), min(tint[2], 0.94)])
    return tint / tint.mean()


def on_globe(points, centre, radius, view):
    """Points of a sheet carried along ``view`` (towards the camera) to a smooth globe.

    Reading the eye image there keeps the iris round where the sheet rises to the lids.
    Rays that miss the globe end at their closest point.
    """
    offset = np.asarray(points, float) - centre
    ray = -np.asarray(view, float) / np.linalg.norm(view)
    along = offset @ ray
    half = np.sqrt(np.maximum(along**2 - (offset**2).sum(-1) + radius**2, 0))
    return points + (-along - half)[..., None] * ray

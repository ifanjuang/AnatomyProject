"""Remove what is not skin from a baked face texture: painted lashes, stray strands, abrupt relief edges."""

import numpy as np
from scipy import ndimage as ndi


def radial_strokes(luminance, distance, *, size=7, contrast=0.10, share=0.5):
    """Mask thin dark strokes that leave the eye (lashes), not those that circle it (folds).

    luminance is a log image, distance the distance to the eye opening."""
    luminance = np.asarray(luminance, float)
    ry, rx = np.gradient(ndi.gaussian_filter(np.asarray(distance, float), 2))
    norm = np.hypot(rx, ry) + 1e-9
    rx, ry = rx / norm, ry / norm
    thin = ndi.grey_closing(luminance, size=size) - luminance
    gx = ndi.gaussian_filter(luminance, 1, order=(0, 1))
    gy = ndi.gaussian_filter(luminance, 1, order=(1, 0))
    xx, yy, xy = (ndi.gaussian_filter(v, 1.8) for v in (gx * gx, gy * gy, gx * gy))
    along = (xx * rx * rx + 2 * xy * rx * ry + yy * ry * ry) / (xx + yy + 1e-12)
    return (thin > contrast) & (along < share)


def fill_from_neighbours(image, mask, valid, scales=(3, 7, 16, 36)):
    """Replace masked pixels by nearby valid colour, finest scale first."""
    image, mask = np.asarray(image, float), np.asarray(mask, bool)
    source = (np.asarray(valid, bool) & ~mask).astype(float)
    total, left = np.zeros_like(image), np.ones(mask.shape)
    for sigma in scales:
        weight = ndi.gaussian_filter(source, sigma)
        mean = np.stack([ndi.gaussian_filter(image[..., c] * source, sigma) for c in range(image.shape[-1])], -1)
        mean /= np.maximum(weight, 1e-6)[..., None]
        part = np.clip(weight / 0.3, 0, 1) ** 2 * left
        total += mean * part[..., None]
        left -= part
    result = image.copy()
    reached = mask & (left < 1 - 1e-6)
    result[reached] = (total / np.maximum(1 - left, 1e-9)[..., None])[reached]
    return result


def fade_relief(normal, seen, width):
    """Fade a tangent normal map to flat before the edge of the area the photos really saw."""
    distance = ndi.distance_transform_edt(np.asarray(seen, bool))
    weight = np.clip((distance - 1) / width, 0, 1)
    weight = (weight * weight * (3 - 2 * weight))[..., None]
    flat = np.array([0.0, 0.0, 1.0])
    result = flat + (np.asarray(normal, float) - flat) * weight
    return result / np.linalg.norm(result, axis=-1, keepdims=True)


def fuse_detail(images, weights, *, sigma=8, feather=24):
    """Skin grain of several photos: measured in each photo, then blended, so photo borders leave no line."""
    total, norm = 0.0, 0.0
    for image, weight in zip(images, weights):
        image, seen = np.asarray(image, float), np.asarray(weight) > 0
        area = np.maximum(ndi.gaussian_filter(seen.astype(float), sigma), 1e-6)
        smooth = np.stack([ndi.gaussian_filter(image[..., c] * seen, sigma) / area for c in range(image.shape[-1])], -1)
        detail = np.log(np.maximum(image, 1e-4)) - np.log(np.maximum(smooth, 1e-4))
        part = (weight * np.clip(ndi.distance_transform_edt(np.pad(seen, 1))[1:-1, 1:-1] / feather, 0, 1))[..., None]
        total, norm = total + detail * part, norm + part
    return np.exp(np.clip(total / np.maximum(norm, 1e-9), -0.55, 0.5))


def even_skin(colour, mirrored, *, symmetry=0.85, tint=0.8, level=0.25):
    """Low-frequency log colour with photo lighting reduced; what both sides share (blush) is partly kept."""
    colour, mirrored = np.asarray(colour, float), np.asarray(mirrored, float)
    balanced = colour + symmetry * (mirrored - colour) / 2
    grey = balanced.mean(-1, keepdims=True)
    middle = np.median(balanced.reshape(-1, colour.shape[-1]), axis=0)
    hue, middle_hue = balanced - grey, middle - middle.mean()
    result = middle.mean() + (grey - middle.mean()) * (1 - level) + middle_hue + (hue - middle_hue) * (1 - tint)
    return result - np.median((result - colour).reshape(-1, colour.shape[-1]), axis=0)


def flatten_painted_edge(normal_map, weight, sigma):
    """Retire d'une carte de relief (vecteurs unitaires) les formes plus larges que `sigma` là où `weight` vaut 1.

    Une ombre de photo lue comme du relief dessine un second bord à côté du vrai ; les pores restent.
    """
    weight = np.asarray(weight, float)[..., None]
    fine = normal_map - ndi.gaussian_filter(normal_map, (sigma, sigma, 0))
    result = normal_map * (1 - weight) + (np.array([0.0, 0.0, 1.0]) + fine) * weight
    return result / np.maximum(np.linalg.norm(result, axis=-1, keepdims=True), 1e-9)


def bounded_grain(log_detail, bright=0.16, dark=0.45, tint=0.07):
    """Borne le grain de peau (log RVB) : la couleur varie peu et le clair moins que le sombre."""
    level = log_detail.mean(-1, keepdims=True)
    limit = lambda x, k: k * np.tanh(x / k)  # noqa: E731
    return np.where(level > 0, limit(level, bright), limit(level, dark)) + limit(log_detail - level, tint)

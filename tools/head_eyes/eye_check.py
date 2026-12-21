"""Compare the eyes of a photo with those of a render made with the same camera.

Both images go through the same measurements. Iris and brow colours are relative to the
sclera and to nearby skin, so a different exposure or white balance is not an error.
"""

import cv2
import numpy as np

UPPER = {"right": [33, 246, 161, 160, 159, 158, 157, 173, 133], "left": [263, 466, 388, 387, 386, 385, 384, 398, 362]}
LOWER = {"right": [33, 7, 163, 144, 145, 153, 154, 155, 133], "left": [263, 249, 390, 373, 374, 380, 381, 382, 362]}
BROW = {"right": [70, 63, 105, 66, 107, 55, 65, 52, 53, 46], "left": [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]}
IRIS = {"right": 468, "left": 473}
LIMITS = {"width_pct": 8, "height_pct": 15, "tilt_deg": 2.5, "corners_pct": 2.5, "iris_tone_pct": 25,
          "iris_hue": 0.05, "brow_tone_pct": 25, "brow_hue": 0.05}


def _mask(shape, polygon):
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.round(np.asarray(polygon) * 8).astype(np.int32)], 1, cv2.LINE_8, 3)
    return mask > 0


def _hue(colour):
    return (colour / max(colour.sum(), 1e-6))[[0, 2]]


def measure(image, landmarks):
    """Eye shape and relative colours from an sRGB uint8 image and 478 landmarks."""
    light = (np.asarray(image, float) / 255) ** 2.2
    points, shape, grey = np.asarray(landmarks, float), image.shape[:2], light.mean(-1)
    line = points[263] - points[33]
    distance = np.linalg.norm(line)
    line, middle = line / distance, points[[33, 133, 263, 362]].mean(0)
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    result = {}
    for side, sign in (("right", 1), ("left", -1)):
        upper, lower = points[UPPER[side]], points[LOWER[side]]
        outer, inner = upper[0], upper[-1]
        width = np.linalg.norm(outer - inner)
        axis = (outer - inner) / width
        up = np.array([axis[1], -axis[0]])
        up = up if up[1] < 0 else -up
        tilt = -(axis[0] * line[1] - axis[1] * line[0]) * sign
        eye = {"width": width / distance, "tilt": float(np.degrees(np.arcsin(np.clip(tilt, -1, 1)))),
               "height": (((upper - inner) @ up).max() - ((lower - inner) @ up).min()) / distance,
               "corners": np.stack([inner - middle, outer - middle]) / distance}
        centre = points[IRIS[side]]
        ring = points[IRIS[side] + 1:IRIS[side] + 5]
        radius = np.linalg.norm(ring - centre, axis=1).mean()
        inside = _mask(shape, np.concatenate([upper, lower[::-1][1:-1]]))
        inside = cv2.erode(inside.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=max(1, int(0.012 * distance))) > 0
        rho = np.hypot(xx - centre[0], yy - centre[1]) / max(radius, 1e-6)
        iris, white = inside & (rho > 0.5) & (rho < 0.88), inside & (rho > 1.15) & (rho < 2.2)
        if iris.sum() > 30 and white.sum() > 30:
            iris &= grey <= np.quantile(grey[iris], 0.85)       # reflections
            white &= grey >= np.quantile(grey[white], 0.5)      # lid shadow
            eye["iris"] = np.median(light[iris], 0) / np.maximum(np.median(light[white], 0), 1e-4)
        lid = np.stack([outer + up * 0.16 * distance, inner + up * 0.16 * distance,
                        inner + up * 0.24 * distance, outer + up * 0.24 * distance])
        skin = np.median(light[_mask(shape, lid)], 0)
        brow = _mask(shape, cv2.convexHull(points[BROW[side]].astype(np.float32))[:, 0])
        brow &= grey <= np.quantile(grey[brow], 0.5)
        eye["brow"] = np.median(light[brow], 0) / np.maximum(skin, 1e-4)
        result[side] = eye
    tone = {side: result[side]["brow"].mean() for side in result}
    for side, other in (("right", "left"), ("left", "right")):
        result[side]["brow_hidden"] = bool(tone[side] < 0.55 * tone[other])  # hair lock in front of it
    return result


def hidden_opening(eye_visible, opening):
    """Share of the lid opening width covered by skin, in percent (0 = fully open).

    Both masks come from a frontal depth render of the mesh. A landmark detector guesses
    the eye corner even where skin covers it, so ``measure`` alone misses this defect.
    """
    eye, whole = np.asarray(eye_visible, bool), np.asarray(opening, bool)
    columns = whole.any(0)
    if not columns.any():
        raise ValueError("Empty lid opening")
    return float(100 * (1 - (eye & whole).any(0).sum() / columns.sum()))


def compare(photo, render, limits=LIMITS):
    """Signed gaps per eye and the list of those above their limit."""
    gaps, alerts = {}, []
    for side in photo:
        a, b = photo[side], render[side]
        gap = {"width_pct": 100 * (b["width"] / a["width"] - 1), "height_pct": 100 * (b["height"] / a["height"] - 1),
               "tilt_deg": b["tilt"] - a["tilt"],
               "corners_pct": 100 * np.linalg.norm(b["corners"] - a["corners"], axis=1).max()}
        parts = [p for p in ("iris", "brow") if p in a and p in b and not (p == "brow" and a["brow_hidden"])]
        for part in parts:
            gap[f"{part}_tone_pct"] = 100 * (b[part].mean() / max(a[part].mean(), 1e-6) - 1)
            gap[f"{part}_hue"] = np.linalg.norm(_hue(b[part]) - _hue(a[part]))
        gaps[side] = {k: float(v) for k, v in gap.items()}
        alerts += [(side, k, v) for k, v in gaps[side].items() if abs(v) > limits[k]]
    return gaps, alerts

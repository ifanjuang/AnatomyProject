"""Opening, gaze and shading of the eyes on the rest head, taken from one photo.

A rest pose invents its own lid opening and a straight-ahead gaze. These helpers keep
both close to the photo that the head is judged on.
"""

import numpy as np

NEARLY_CLOSED = 0.18


def _unit(vector):
    vector = np.asarray(vector, float)
    return vector / np.maximum(np.linalg.norm(vector, axis=-1, keepdims=True), 1e-12)


def lid_aspect(upper, lower):
    """Opening height over width. ``upper`` runs from corner to corner, in pixels."""
    upper, lower = np.asarray(upper, float), np.asarray(lower, float)
    axis = upper[-1] - upper[0]
    width = np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]]) / width
    return float(np.ptp((np.concatenate([upper, lower]) - upper[0]) @ normal) / width)


def opening_view(aspects, main, *, closed=NEARLY_CLOSED):
    """Photo that sets the rest opening: the main one, else the widest open, else None."""
    if aspects[main] > closed:
        return main
    best = int(np.argmax(aspects))
    return best if aspects[best] > closed else None


def gaze_direction(pixel, intrinsics, centre, radius):
    """Unit axis from the globe centre to the point of the globe seen at ``pixel``."""
    ray = _unit(np.linalg.solve(np.asarray(intrinsics, float), [pixel[0], pixel[1], 1.0]))
    centre = np.asarray(centre, float)
    along = ray @ centre
    disc = along**2 - centre @ centre + radius**2
    return None if disc <= 0 else _unit(ray * (along - np.sqrt(disc)) - centre)


def centre_globes(left, right, radius, *, max_angle=4.0, max_shift=0.0016):
    """Shift of each globe (head frame, z forward) that explains an implausible gaze gap.

    Both eyes look almost the same way. Beyond ``max_angle`` degrees between them, the
    gap is read as a badly centred globe and turned into a sideways shift.
    """
    middle, shifts = _unit(np.add(left, right)), []
    for axis in (np.asarray(left, float), np.asarray(right, float)):
        angle = np.degrees(np.arccos(np.clip(axis @ middle, -1, 1)))
        kept = _unit(middle + min(1, max_angle / 2 / max(angle, 1e-6)) * (axis - middle))
        shift = radius * (axis - kept) * [1, 1, 0]
        shifts.append(shift * min(1, max_shift / max(np.linalg.norm(shift), 1e-12)))
    return shifts


def sphere_normals(points, sample):
    """Smooth normals for a sheet in front of the eye, from a sphere fitted on ``sample``.

    The sheet rises near the lids to leave no gap; shaded as is, it draws a false fold.
    """
    sample = np.asarray(sample, float)
    system = np.c_[2 * sample, np.ones(len(sample))]
    centre = np.linalg.lstsq(system, (sample**2).sum(1), rcond=None)[0][:3]
    return _unit(np.asarray(points, float) - centre)


def two_tone(sectors, white, *, hue=(0.36, 0.46), level=(0.15, 0.25)):
    """0 for a plain iris, 1 for an iris whose colour clearly changes with the side.

    ``sectors`` are linear median colours by angle, ``white`` the mean level of the white.
    The level test keeps very dark irises out: their hue is only noise.
    """
    sectors = np.asarray(sectors, float)
    gap = lambda c: np.linalg.norm(c[:, None] - c[None], axis=-1).max()
    ramp = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1)
    return float(ramp(gap(sectors / sectors.sum(1, keepdims=True)), *hue) * ramp(gap(sectors) / white, *level))

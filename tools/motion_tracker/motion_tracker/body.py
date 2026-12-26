"""Body frames from a pose: stabilised tracking, orientation and suggested markers.

Landmark indices follow MediaPipe Pose; "g"/"d" are the subject's left and right.
Pure NumPy: any pose provider with the same layout can be used.
"""
import numpy as np

SEGMENTS = {"tronc": ((11, 12), (23, 24)), "cuisse_g": ((23,), (25,)), "cuisse_d": ((24,), (26,)),
            "bras_g": ((11,), (13,)), "bras_d": ((12,), (14,))}
CANON_LENGTH, CANVAS_W, CANVAS_H, CANON_TOP = 300.0, 600, 760, 200.0


def landmarks(pose, key="landmarks_px", size=2):
    """(n, 33, size) array with NaN where no body was found."""
    return np.array([np.full((33, size), np.nan) if p is None else np.asarray(p, float)[:, :size]
                     for p in pose[key]])


def _filled_smooth(values, window):
    index = np.arange(len(values))
    good = np.isfinite(values)
    if not good.any():
        raise ValueError("Aucune pose détectée")
    filled = np.interp(index, index[good], values[good])
    kernel = np.hanning(window + 2)[1:-1]
    return np.convolve(np.pad(filled, window // 2, "edge"), kernel / kernel.sum(), "valid")


def segment_ends(pose, name, window=9):
    """Smoothed image positions (n, 2) of both ends of a body segment."""
    points = landmarks(pose)
    out = []
    for joints in SEGMENTS[name]:
        end = points[:, list(joints)].mean(axis=1)
        out.append(np.stack([_filled_smooth(end[:, c], window) for c in (0, 1)], axis=1))
    return out


def transforms(pose, name):
    """Per-frame image->canonical similarity (n, 3, 3): segment vertical, fixed length.

    The scale is smoothed over a longer window so that pose jitter does not breathe.
    """
    start, end = segment_ends(pose, name)
    axis = end - start
    length = _filled_smooth(np.linalg.norm(axis, axis=1), 21)
    theta = np.arctan2(axis[:, 0], axis[:, 1])
    out = np.zeros((len(axis), 3, 3))
    out[:, 2, 2] = 1
    for k in range(len(axis)):
        s = CANON_LENGTH / max(length[k], 1.0)
        c, sn = np.cos(theta[k]), np.sin(theta[k])
        out[k, :2, :2] = s * np.array([[c, -sn], [sn, c]])
        out[k, :2, 2] = np.array((CANVAS_W / 2, CANON_TOP)) - out[k, :2, :2] @ start[k]
    return out


def apply(matrix, points):
    points = np.asarray(points, dtype=np.float64)
    return points @ matrix[:2, :2].T + matrix[:2, 2]


def nearest_segment(pose, frame, point):
    """Body segment closest to a point in one frame; the trunk wins inside the torso."""
    points = landmarks(pose)[frame]
    if not np.isfinite(points[[11, 12, 23, 24]]).all():
        return "tronc"
    shoulders, hips = points[[11, 12]], points[[23, 24]]
    half = .6 * max(np.linalg.norm(shoulders[0] - shoulders[1]), np.linalg.norm(hips[0] - hips[1]))
    best = None
    for name, (first, second) in SEGMENTS.items():
        a, b = points[list(first)].mean(axis=0), points[list(second)].mean(axis=0)
        if not np.isfinite(b).all():
            continue
        t = np.clip(np.dot(point - a, b - a) / max(np.dot(b - a, b - a), 1e-9), 0, 1)
        distance = np.linalg.norm(point - a - t * (b - a))
        if name == "tronc":
            distance = max(distance - half, 0)
        if best is None or distance < best[0]:
            best = (distance, name)
    return best[1]


def trunk_axis(pose):
    """Unit vector shoulders->hips (n, 2) and perspective factor (median length / length)."""
    start, end = segment_ends(pose, "tronc")
    axis = end - start
    length = _filled_smooth(np.linalg.norm(axis, axis=1), 21)
    return axis / np.linalg.norm(axis, axis=1, keepdims=True), np.median(length) / length


def orientation(pose):
    """"face", "dos", "profil" or None per frame, from the hips in estimated 3D."""
    world = landmarks(pose, "landmarks_world_m", 3)
    hips = world[:, 23] - world[:, 24]
    # Combine the two transverse axes. A collapsed hip estimate alone is unreliable.
    shoulders = world[:, 11] - world[:, 12]
    for axis in (hips, shoulders):
        length = np.linalg.norm(axis[:, [0, 2]], axis=1)
        valid = np.isfinite(length) & (length > .01)
        axis[valid] /= length[valid, None]
        axis[~valid] = 0
    hips += shoulders
    hips[np.linalg.norm(hips[:, [0, 2]], axis=1) < .5] = np.nan
    yaw = np.abs(np.degrees(np.arctan2(hips[:, 2], hips[:, 0])))
    return [None if not np.isfinite(y) else "face" if y < 35 else "dos" if y > 145 else "profil" for y in yaw]


def stable_segments(pose, fps, views=("face", "dos"), seconds=.8):
    """[first, last) ranges where the orientation stays the same."""
    seen, out, first = orientation(pose), [], 0
    # Bridge only brief interruptions bounded by the same view. No landmark synthesis.
    gap = int(.10 * fps)
    for k in range(1, len(seen)):
        previous = seen[k - 1]
        if previous in views and seen[k] in (None, "profil"):
            end = k
            while end < len(seen) and end - k < gap and seen[end] in (None, "profil"):
                end += 1
            if end < len(seen) and seen[end] == previous:
                seen[k:end] = [previous] * (end - k)
    for k in range(1, len(seen) + 1):
        if k == len(seen) or seen[k] != seen[first]:
            if seen[first] in views and k - first >= seconds * fps:
                out.append([first, k])
            first = k
    return out


# (u, v) on the trunk: u in shoulder widths from the midline, v from shoulders (0) to hips (1).
SUGGESTED = {
    "face": {"thorax": ("reference", (0, .12)), "sein_g": ("region", (.22, .34, .15, .11)),
             "sein_d": ("region", (-.22, .34, .15, .11)), "nombril": ("point", (0, .78)),
             "ventre": ("region", (0, .72, .22, .14)), "cuisse_g": ("region", (.18, 1.35, .1, .18)),
             "cuisse_d": ("region", (-.18, 1.35, .1, .18))},
    "dos": {"lombes": ("reference", (0, .72)), "fesse_g": ("region", (-.17, 1.1, .14, .13)),
            "fesse_d": ("region", (.17, 1.1, .14, .13)), "hanche_g": ("region", (-.3, .9, .08, .1)),
            "hanche_d": ("region", (.3, .9, .08, .1)), "cuisse_g": ("region", (-.18, 1.4, .1, .18)),
            "cuisse_d": ("region", (.18, 1.4, .1, .18))},
}


def suggest(pose, frame):
    """Approximate markers for one frame: {name: (role, point or polygon)}. Check them by eye."""
    view = orientation(pose)[frame]
    if view not in SUGGESTED:
        raise ValueError("Choisissez une image vue de face ou de dos")
    p = landmarks(pose)[frame]
    top, bottom = p[[11, 12]].mean(axis=0), p[[23, 24]].mean(axis=0)
    down = bottom - top
    across = p[11] - p[12]  # towards the subject's left, in the image
    width = np.linalg.norm(across)
    side = across / width
    if view == "dos":
        side = -side  # u stays "towards image right"

    def place(u, v):
        return top + v * down + u * width * side

    out = {}
    for name, (role, spec) in SUGGESTED[view].items():
        if role == "region":
            u, v, du, dv = spec
            out[name] = (role, [place(u - du, v - dv).tolist(), place(u + du, v - dv).tolist(),
                                place(u + du, v + dv).tolist(), place(u - du, v + dv).tolist()])
        else:
            out[name] = (role, place(*spec).tolist())
    return out


SERIES = {
    "Selon la vue (face ou dos)": (),
    "Poitrine · face": ("thorax", "sein_g", "sein_d"),
    "Ventre · face": ("thorax", "nombril", "ventre"),
    "Bassin et fessiers · dos": ("lombes", "fesse_g", "fesse_d", "hanche_g", "hanche_d"),
    "Cuisses": ("cuisse_g", "cuisse_d"),
}
LIMBS = {"Bras gauche": (11, 13), "Bras droit": (12, 14),
         "Mollet gauche": (25, 27), "Mollet droit": (26, 28)}


def suggest_series(pose, frame, series):
    if series in LIMBS:
        a, b = LIMBS[series]
        start, end = landmarks(pose)[frame, [a, b]]
        if not np.isfinite([start, end]).all() or np.linalg.norm(end - start) < 2:
            raise ValueError("Membre non visible. Choisissez une autre image ou placez les points à la main.")
        side = "g" if a % 2 else "d"
        ref, point = ("epaule", "bras") if a < 20 else ("genou", "mollet")
        return {f"{ref}_{side}": ("reference", start.tolist()),
                f"{point}_{side}": ("point", ((start + end) / 2).tolist())}
    proposed = suggest(pose, frame)
    wanted = SERIES[series]
    if not wanted:
        return proposed
    if not all(name in proposed for name in wanted):
        raise ValueError("La pose ne correspond pas à cette série. Vérifiez la vue de face ou de dos.")
    return {k: v for k, v in proposed.items() if k in wanted or v[0] == "reference"}

"""Relative motion, reference acceleration and damped-oscillator fit (NumPy only)."""
import numpy as np

DAMPINGS = np.arange(.05, 1.001, .05)
STILL = 1e-6  # mm or m/s^2: below this a signal carries no information


def max_frequency(fps):
    """Highest frequency searched: four images per cycle, between 10 and 30 Hz."""
    return float(min(30.0, max(10.0, fps / 4)))


def frequencies(fps):
    grid = np.r_[np.arange(1.0, 10.01, .25), np.arange(10.5, 30.01, .5)]
    return grid[grid <= max_frequency(fps) + 1e-9]


def fill_gaps(values, max_gap=4):
    values = np.asarray(values, dtype=np.float64)
    good = np.isfinite(values)
    if good.sum() < 2:
        return values.copy()
    index = np.arange(len(values))
    out = np.interp(index, index[good], values[good])
    start = None
    for k in range(len(values) + 1):
        if k < len(values) and not good[k]:
            start = k if start is None else start
        elif start is not None:
            if k - start > max_gap or start == 0 or k == len(values):
                out[start:k] = np.nan
            start = None
    return out


def runs(mask, minimum):
    """[first, last) ranges where mask is true for at least `minimum` samples."""
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= minimum]


def detrend(values, fps, seconds=.6):
    """Remove slow drift (posture, turning) with a moving average, along the first axis."""
    values = np.asarray(values, dtype=np.float64)
    k = min(int(seconds * fps) | 1, (len(values) - 1) | 1)
    padding = [(k // 2, k // 2)] + [(0, 0)] * (values.ndim - 1)
    padded = np.pad(values, padding, "reflect", reflect_type="odd")
    total = np.cumsum(np.concatenate((np.zeros_like(padded[:1]), padded)), axis=0)
    return values - ((total[k:] - total[:-k]) / k)[:len(values)]


def second_derivative(values, fps, window=.033):
    half = max(2, int(round(window * fps)))
    out = np.empty(len(values))
    for i in range(len(values)):
        a, b = max(0, i - half), min(len(values), i + half + 1)
        t = (np.arange(a, b) - i) / fps
        out[i] = 2 * np.polyfit(t, values[a:b], 2)[0]
    return out


def oscillator(acceleration, fps, frequency, damping, substeps=8):
    """Response (m) of x'' + 2 z w x' + w^2 x = -a(t), starting at rest.

    frequency and damping may be arrays of the same shape: one column per pair.
    """
    w, z = np.broadcast_arrays(2 * np.pi * np.asarray(frequency, float), np.asarray(damping, float))
    dt = 1 / fps / substeps
    fine = np.interp(np.arange(len(acceleration) * substeps) / substeps, np.arange(len(acceleration)), acceleration)
    x, v = np.zeros(w.shape), np.zeros(w.shape)
    drag, spring = 2 * z * w, w * w
    out = np.empty((len(acceleration),) + w.shape)
    for i, a in enumerate(fine):
        v += dt * (-a - drag * v - spring * x)
        x += dt * v
        if i % substeps == 0:
            out[i // substeps] = x
    return out


def _travel(centre, camera, unit, perspective, column):
    """Reference displacement along a (possibly turning) axis, camera motion removed.

    Summed step by step, so that a rotating axis does not turn the distance to the
    image origin into motion. With the image vertical it is the plain coordinate.
    """
    scale = np.broadcast_to(np.asarray(perspective, dtype=np.float64), len(centre))
    travel, last = np.full(len(centre), np.nan), None
    for k in np.flatnonzero(np.isfinite(centre[:, 0]) & np.isfinite(unit[:, 0]) & np.isfinite(scale)):
        point = np.linalg.solve(camera[k], np.r_[centre[k], 1])[:2]
        direction = np.linalg.solve(camera[k][:2, :2], unit[k])
        direction = direction / np.linalg.norm(direction)
        if last is None:
            travel[k] = point[column]
        else:
            mean = direction + last[1]
            travel[k] = travel[last[3]] + np.dot(point - last[0], mean / np.linalg.norm(mean)) * (scale[k] + last[2]) / 2
        last = (point, direction, scale[k], k)
    return travel


def relative_motion(result, mm_per_px, axis="vertical"):
    """Position of each track relative to the reference, and reference position (mm).

    "vertical" is image-down, "lateral" image-right. With a pose or a three-mark
    frame, both the relative part and the reference motion are taken along and
    across the body axis, so that they can be compared.
    """
    references = [t for t in result["tracks"].values() if t["role"] == "reference"]
    if not references:
        raise ValueError("Place at least one reference point")
    if axis not in ("vertical", "lateral"):
        raise ValueError("Unknown axis")
    stack = np.stack([t["position"] for t in references])
    # NaN as soon as one reference is lost
    centre = result["origin"] if "marks_down" in result else stack.mean(axis=0)
    column = 1 if axis == "vertical" else 0
    down = result.get("marks_down", result.get("trunk_down"))
    if down is None:
        down = np.tile((0.0, 1.0), (len(centre), 1))
    perspective = result.get("perspective", 1.0)
    unit = down if axis == "vertical" else np.stack((down[:, 1], -down[:, 0]), axis=1)
    moved = _travel(centre, result["camera"], unit, perspective, column) * mm_per_px
    relative = {name: np.sum((t["position"] - centre) * unit, axis=1) * perspective * mm_per_px
                for name, t in result["tracks"].items() if t["role"] != "reference"}
    return moved, relative


def _segments(height, values, fps, ranges, warm, window=.033):
    both = np.isfinite(height) & np.isfinite(values)
    out = []
    for first, last in ranges:
        for a, b in runs(both[first:last], minimum=warm + int(.4 * fps)):
            a, b = a + first, b + first
            acceleration = second_derivative(height[a:b] / 1000, fps, window)
            out.append((acceleration, detrend(values[a:b], fps)))
    return out


def _errors(parts, fps, frequency, damping, warm):
    """Mean squared residual for each (frequency, damping) pair."""
    total, count = 0.0, 0
    for acceleration, measured in parts:
        model = detrend(oscillator(acceleration, fps, frequency, damping) * 1000, fps)[warm:]
        residual = measured[warm:].reshape((-1,) + (1,) * (model.ndim - 1)) - model
        total = total + np.sum((residual - residual.mean(axis=0)) ** 2, axis=0)
        count += len(residual)
    return total / count


def _best(parts, fps, warm):
    searched = frequencies(fps)
    f, z = np.meshgrid(searched, DAMPINGS, indexing="ij")
    grid = _errors(parts, fps, f, z, warm)
    i, j = np.unravel_index(grid.argmin(), grid.shape)
    return float(searched[i]), float(DAMPINGS[j]), grid


def _correlation(a, b):
    """Rounded correlation, or None when one of the signals is constant."""
    if np.std(a) < STILL or np.std(b) < STILL:
        return None
    return round(float(np.corrcoef(a, b)[0, 1]), 2)


def fit(height, values, fps, ranges):
    """Fit one track; with two or more segments, also judge on each held-out one."""
    warm = int(.33 * fps)
    parts = _segments(height, values, fps, ranges, warm)
    if not parts:
        return dict(exploitable=False, reason="aucun segment continu assez long")
    measured = np.concatenate([m[warm:] for _, m in parts])
    if np.std(measured) < STILL:
        return dict(exploitable=False, reason="signal constant sur cet axe", segments=len(parts), images=len(measured))
    acceleration = np.concatenate([a[warm:] for a, _ in parts])
    # strength of the excitation: judged on a 0.1 s window so that tracking noise does not count
    smoothed = _segments(height, values, fps, ranges, warm, window=.1)
    strength = np.concatenate([a[warm:] for a, _ in smoothed])
    frequency, damping, grid = _best(parts, fps, warm)
    variance = float(np.var(measured))
    explained = 1 - float(grid.min()) / variance if variance > 0 else 0.0
    near = grid <= grid.min() * 1.1
    searched = frequencies(fps)
    other = _best(smoothed, fps, warm)
    report = dict(segments=len(parts), images=len(measured),
                  amplitude_p95_p5_mm=round(float(np.percentile(measured, 95) - np.percentile(measured, 5)), 1),
                  acceleration_p95_m_s2=round(float(np.percentile(np.abs(strength), 95)), 1),
                  correlation_acceleration=_correlation(acceleration, measured),
                  frequence_Hz=frequency, amortissement=round(damping, 2),
                  plage_frequence_Hz=[float(searched[near.any(1)].min()), float(searched[near.any(1)].max())],
                  plage_amortissement=[round(float(DAMPINGS[near.any(0)].min()), 2),
                                       round(float(DAMPINGS[near.any(0)].max()), 2)],
                  part_expliquee=round(explained, 2), frequence_max_recherchee_Hz=max_frequency(fps),
                  avec_lissage_0_1s=dict(frequence_Hz=other[0], amortissement=round(other[1], 2)))
    if len(parts) > 1:
        held = []
        for h, test in enumerate(parts):
            f, z, _ = _best(parts[:h] + parts[h + 1:], fps, warm)
            spread = float(np.var(test[1][warm:]))
            held.append(round(1 - float(_errors([test], fps, f, z, warm)) / spread, 2) if spread > STILL ** 2 else None)
        report["part_expliquee_segment_reserve"] = held
    reasons = []
    if report["acceleration_p95_m_s2"] < 3:
        reasons.append("mouvement imposé trop faible")
    if explained < .5:
        reasons.append("le modèle explique moins de la moitié du mouvement")
    if frequency in (searched[0], searched[-1]):
        reasons.append("fréquence en butée de recherche")
    report["exploitable"] = not reasons
    if reasons:
        report["reason"] = " ; ".join(reasons)
    return report

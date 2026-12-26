"""Frame timing: real instants, dropped or repeated frames, and what the rate allows to measure."""
from dataclasses import replace

import numpy as np

from . import analysis

PER_PERIOD = 10  # images per oscillation needed for a damping one can use


def regular(times):
    """Average rate, and whether every frame is within a tenth of a step of a regular clock."""
    times = np.asarray(times, dtype=np.float64)
    if len(times) < 2 or not (np.diff(times) > 0).all():
        raise ValueError("Instants des images illisibles")
    fps = (len(times) - 1) / (times[-1] - times[0])
    return float(fps), bool(np.abs((times - times[0]) * fps - np.arange(len(times))).max() < .1)


def repeated(frames):
    """Indices of frames identical to the previous one in a video that otherwise moves."""
    small = [f[::4, ::4].astype(np.int16) for f in frames]
    change = np.array([np.abs(b - a).mean() for a, b in zip(small, small[1:])])
    if not len(change) or np.median(change) < .2:
        return []
    return (np.flatnonzero(change < .02 * np.median(change)) + 1).tolist()


def _resample(times, values, grid):
    """Cubic interpolation on the four closest samples; linear next to a hole, empty inside one."""
    values = np.asarray(values, dtype=np.float64)
    n, shape = len(times), (-1,) + (1,) * (values.ndim - 1)
    right = np.clip(np.searchsorted(times, grid, side="left"), 1, n - 1)
    w = ((grid - times[right - 1]) / (times[right] - times[right - 1])).reshape(shape)
    linear = np.where(w <= 1e-9, values[right - 1], np.where(w >= 1 - 1e-9, values[right],
                                                             values[right - 1] * (1 - w) + values[right] * w))
    if n < 4:
        return linear
    index = np.clip(right - 2, 0, n - 4)[:, None] + np.arange(4)
    cubic = 0
    for i in range(4):
        weight = np.ones(len(grid))
        for j in range(4):
            if i != j:
                weight = weight * (grid - times[index[:, j]]) / (times[index[:, i]] - times[index[:, j]])
        cubic = cubic + weight.reshape(shape) * values[index[:, i]]
    return np.where(np.isfinite(cubic), cubic, linear)


def uniform(project, result, pose):
    """The same measurements on a regular clock; unchanged when the video already has one."""
    if "times" not in result:
        return project, result, pose
    times, n, fps = np.asarray(result["times"]), result["count"], result["fps"]
    grid = np.arange(n) / fps

    def move(value):
        return _resample(times, value, grid) if isinstance(value, np.ndarray) and len(value) == n else value

    out = {k: move(v) for k, v in result.items() if k not in ("times", "tracks")}
    out["tracks"] = {name: {k: move(v) for k, v in t.items()} for name, t in result["tracks"].items()}
    if pose is not None:
        pose = dict(pose)
        for key in ("landmarks_px", "landmarks_world_m"):
            size = next((np.shape(p) for p in pose[key] if p is not None), None)
            if size:
                pose[key] = list(move(np.array([np.full(size, np.nan) if p is None else p for p in pose[key]], float)))
    edges = np.r_[times, n / fps]
    segments = [[int(round(edges[min(a, n)] * fps)), min(n, int(round(edges[min(b, n)] * fps)))]
                for a, b in project.segments]
    return replace(project, segments=segments), out, pose


def report(result):
    """What the frame rate of this video allows to measure."""
    fps = result["fps"]
    out = dict(images_par_s=round(fps, 2), pas_regulier="times" not in result,
               images_repetees=len(result.get("repeated", [])),
               frequence_max_recherchee_Hz=analysis.max_frequency(fps), frequence_max_conseillee_Hz=round(fps / PER_PERIOD, 1))
    warnings = []
    if "times" in result:
        out["trou_max_ms"] = round(1000 * float(np.diff(result["times"]).max()), 1)
        warnings.append("cadence irrégulière : mesures remises à pas régulier, les trous sont interpolés")
    if out["images_repetees"]:
        warnings.append("images répétées : la cadence réelle est plus basse que celle annoncée")
    if fps < 60:
        warnings.append("moins de 60 images/s : amortissement et pics rapides peu fiables ; filmer à 120 ou 240")
    if warnings:
        out["attention"] = " ; ".join(warnings)
    return out

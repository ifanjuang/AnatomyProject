"""Surface curvature and tilt at each marker, read from the workshop's "courbure" raw file (.npz)."""
import numpy as np


def load(path):
    with np.load(path, allow_pickle=False) as data:
        if not {"courbure", "normales", "instants_s"} <= set(data.files):
            raise ValueError("Ce fichier n'est pas une analyse « Courbure » d'une vidéo (données brutes)")
        out = {k: data[k].astype(np.float64) for k in ("courbure", "normales", "instants_s")}
    n = len(out["instants_s"])
    if n < 2 or len(out["courbure"]) != n or out["normales"].shape != out["courbure"].shape + (3,):
        raise ValueError("Fichier de courbure incomplet")
    return out


def _between(times, values, when, hole):
    """Linear in time; empty outside the samples and across holes longer than `hole` seconds."""
    right = np.clip(np.searchsorted(times, when), 1, len(times) - 1)
    a, b = times[right - 1], times[right]
    w = ((when - a) / (b - a)).reshape((-1,) + (1,) * (values.ndim - 1))
    out = np.where(w <= 1e-6, values[right - 1], np.where(w >= 1 - 1e-6, values[right],
                                                         values[right - 1] * (1 - w) + values[right] * w))
    out[(when < times[0] - 1e-3) | (when > times[-1] + 1e-3) | (b - a > hole)] = np.nan
    return out


def _around(image, x, y, radius):
    x, y = int(round(x)), int(round(y))
    if not (0 <= x < image.shape[1] and 0 <= y < image.shape[0]):
        return np.full(image.shape[2:], np.nan)
    patch = image[max(y - radius, 0):y + radius + 1, max(x - radius, 0):x + radius + 1].reshape((-1,) + image.shape[2:])
    good = np.isfinite(patch.reshape(len(patch), -1)).all(axis=1)
    return np.median(patch[good], axis=0) if good.sum() >= .5 * len(patch) else np.full(image.shape[2:], np.nan)


def attach(result, data):
    """Add `courbure` and `inclinaison_deg` (against the reference marks) to every track.

    Times are those of the file, so that a clip or a corrected frame rate does not shift anything.
    """
    height, width = data["courbure"].shape[1:]
    if abs(width / height - result["size"][0] / result["size"][1]) > .02:
        raise ValueError("La courbure vient d'une vidéo d'un autre format")
    when, times = result["file_times"], data["instants_s"]
    inside = np.flatnonzero((times >= when[0] - 1e-3) & (times <= when[-1] + 1e-3))
    if len(inside) < 2:
        raise ValueError("La courbure ne couvre pas cet extrait")
    times, step = times[inside], float(np.median(np.diff(times[inside])))
    facing = {}
    for name, track in result["tracks"].items():
        seen = _between(when, track["position"], times, .5) * (width / result["size"][0], height / result["size"][1])
        radius = max(2, int(.02 * width)) if track["role"] == "region" else 2
        bend, normal = np.full(len(times), np.nan), np.full((len(times), 3), np.nan)
        for i, k in enumerate(inside):
            if np.isfinite(seen[i]).all():
                bend[i] = _around(data["courbure"][k], *seen[i], radius)
                normal[i] = _around(data["normales"][k], *seen[i], radius)
        facing[name] = normal / np.linalg.norm(normal, axis=1, keepdims=True)
        track["courbure"] = _between(times, bend, when, 2.5 * step)
    base = [facing[n] for n, t in result["tracks"].items() if t["role"] == "reference"]
    if base:
        base = np.sum(base, axis=0)  # empty as soon as one reference is
        base = base / np.linalg.norm(base, axis=1, keepdims=True)
        for name, track in result["tracks"].items():
            if track["role"] != "reference":
                tilt = np.degrees(np.arccos(np.clip(np.sum(facing[name] * base, axis=1), -1, 1)))
                track["inclinaison_deg"] = _between(times, tilt, when, 2.5 * step)
    result["courbure_images_par_s"] = round(1 / step, 2)

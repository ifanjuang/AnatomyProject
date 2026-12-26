"""How soft tissue follows the joints: displacement against joint angle, and what is left (bounce)."""
import numpy as np

from . import analysis, body

# joint -> the three pose landmarks of its opening angle; 180 = stretched, or arm raised / leg straight
ANGLES = {"epaule_g": (23, 11, 13), "epaule_d": (24, 12, 14), "coude_g": (11, 13, 15), "coude_d": (12, 14, 16),
          "hanche_g": (11, 23, 25), "hanche_d": (12, 24, 26), "genou_g": (23, 25, 27), "genou_d": (24, 26, 28)}
RANGE, LAG, BIN = 15.0, .25, 10.0  # degrees needed, longest delay (s), width of the table steps (degrees)


def angles(pose, fps):
    """Opening angle of each joint in degrees (n,), from the pose in estimated 3D, smoothed over 0.1 s."""
    points = body.landmarks(pose, "landmarks_world_m", 3)
    window, out = max(3, int(.1 * fps) | 1), {}
    for name, (a, b, c) in ANGLES.items():
        u, v = points[:, a] - points[:, b], points[:, c] - points[:, b]
        size = np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1)
        good = size > 1e-6
        if not good.any():
            continue
        cosine = np.full(len(points), np.nan)
        cosine[good] = np.sum(u * v, axis=1)[good] / size[good]
        smooth = body._filled_smooth(np.degrees(np.arccos(np.clip(cosine, -1, 1))), window)
        smooth[~good] = np.nan
        out[name] = smooth
    return out


def _design(angle):
    x = (angle - 90) / 90
    return np.stack((np.ones_like(x), x, x * x), axis=1)


def _delayed(angle, delay, keep):
    out = np.full(len(angle), np.nan)
    out[delay:] = angle[:len(angle) - delay]
    return np.where(keep, out, np.nan)


def follow(angle, values, fps, keep):
    """Fit values = curve(angle a moment ago). The share explained is judged on time blocks left out of the fit."""
    best, delays = None, range(0, int(LAG * fps) + 1, max(1, int(fps / 60)))
    # the same frames for every delay, otherwise their errors cannot be compared
    common = np.isfinite(values) & np.all([np.isfinite(_delayed(angle, d, keep)) for d in delays], axis=0)
    if common.sum() < max(1.5 * fps, 20):
        return dict(erreur="moins de 1,5 s exploitable")
    y = values[common]
    spread = float(np.percentile(angle[common], 95) - np.percentile(angle[common], 5))
    out = dict(plage_angle_deg=round(spread, 1), images=int(common.sum()))
    if spread < RANGE:
        return dict(out, erreur=f"l'articulation bouge de moins de {RANGE:.0f}°")
    if np.ptp(y) < 1e-9:
        return dict(out, erreur="signal constant")
    for d in delays:
        x = _design(_delayed(angle, d, keep)[common])
        solution = np.linalg.lstsq(x, y, rcond=None)[0]
        error = float(np.sum((y - x @ solution) ** 2))
        if best is None or error < best[0]:
            best = (error, d, x, solution)
    _, delay, x, solution = best
    wrong = 0.0
    for block in np.array_split(np.arange(len(y)), 4):
        rest = np.ones(len(y), bool)
        rest[block] = False
        wrong += float(np.sum((y[block] - x[block] @ np.linalg.lstsq(x[rest], y[rest], rcond=None)[0]) ** 2))
    left = y - x @ solution
    used = _delayed(angle, delay, keep)[common]
    low, high = np.percentile(used, (5, 95))
    ends = _design(np.array([low, high])) @ solution
    steps = np.floor(used / BIN).astype(int)
    table = [[int(s * BIN + BIN / 2), float(np.median(y[steps == s]))] for s in np.unique(steps)
             if (steps == s).sum() >= max(3, .05 * fps)]
    return dict(out, part_expliquee=round(1 - wrong / float(np.sum((y - y.mean()) ** 2)), 2),
                variation_sur_la_plage=round(float(ends[1] - ends[0]), 3), par_10_deg=round(float(ends[1] - ends[0]) / (high - low) * 10, 3),
                retard_ms=round(1000 * delay / fps), reste_p95_p5=round(float(np.percentile(left, 95) - np.percentile(left, 5)), 3),
                courbe_angle_valeur=[[a, round(v - table[0][1], 3)] for a, v in table])


def quantities(project, result):
    """{marker: {quantity: values}} of everything measured on each marker."""
    out = {name: {} for name, t in result["tracks"].items() if t["role"] != "reference"}
    if project.mm_per_px > 0 and any(t["role"] == "reference" for t in result["tracks"].values()):
        for axis, label in (("vertical", "vertical_mm"), ("lateral", "lateral_mm")):
            for name, values in analysis.relative_motion(result, project.mm_per_px, axis)[1].items():
                out[name][label] = values
    for name, found in out.items():
        for key in ("area_ratio", "courbure", "inclinaison_deg"):
            if key in result["tracks"][name]:
                found[key] = result["tracks"][name][key]
    return out


def coupling(project, result, pose, ranges):
    """Which joint drives each marker, by how much and how late."""
    if pose is None:
        raise ValueError("Ce moteur demande la pose")
    keep, fps = np.zeros(result["count"], bool), result["fps"]
    for a, b in ranges:
        keep[a:b] = True
    joints, out = angles(pose, fps), {}
    for name, found in quantities(project, result).items():
        out[name] = {}
        for label, values in found.items():
            tried = {j: follow(a, values, fps, keep) for j, a in joints.items()}
            good = sorted((j for j in tried if "part_expliquee" in tried[j]), key=lambda j: -tried[j]["part_expliquee"])
            if not good:
                out[name][label] = dict(erreur=" ; ".join(sorted({t["erreur"] for t in tried.values()})) or "aucune articulation visible")
                continue
            first = good[0]
            twins = [j for j in good[1:] if tried[j]["part_expliquee"] > tried[first]["part_expliquee"] - .1]
            entry = dict(articulation=first, exploitable=tried[first]["part_expliquee"] >= .5, **tried[first],
                         autres={j: tried[j]["part_expliquee"] for j in good[1:]})
            if twins and entry["exploitable"]:
                entry["attention"] = "bougent ensemble, impossible de les départager ici : " + ", ".join([first] + twins)
            out[name][label] = entry
    out["note"] = ("Angle d'ouverture estimé en 3D par la pose. La courbe donne l'écart à son premier angle ; le reste "
                   "contient le rebond et le bruit. Une rotation du corps devant l'appareil imite une déformation.")
    return out

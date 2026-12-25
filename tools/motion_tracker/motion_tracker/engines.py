"""Measurement engines, chosen according to the effect being studied."""
import numpy as np

from . import analysis, body


def _ranges(project, result):
    return [tuple(s) for s in project.segments] or [(0, result["count"])]


def _scaled(project, result):
    if not project.mm_per_px > 0:
        raise ValueError("Définissez l'échelle")
    height, relative = analysis.relative_motion(result, project.mm_per_px)
    return height, {name: analysis.fill_gaps(v) for name, v in relative.items()}


def _parts(values, ranges, fps, minimum=1.0):
    out = []
    for first, last in ranges:
        for a, b in analysis.runs(np.isfinite(values[first:last]), int(minimum * fps)):
            out.append((a + first, b + first))
    return out


def _dominant(values, parts, fps, low=.5, high=10.0):
    spectrum = 0
    for a, b in parts:
        x = values[a:b] - values[a:b].mean()
        spectrum = spectrum + np.abs(np.fft.rfft(x * np.hanning(len(x)), 4096)) ** 2
    frequencies = np.fft.rfftfreq(4096, 1 / fps)
    band = (frequencies > low) & (frequencies < high)
    return float(frequencies[band][spectrum[band].argmax()])


def rebound(project, result, pose):
    """Amplitude and dominant frequency of each marker, with no physical model."""
    height, relative = _scaled(project, result)
    ranges, fps, out = _ranges(project, result), result["fps"], {}
    for name, values in dict(relative, reference=height).items():
        parts = _parts(values, ranges, fps)
        if not parts:
            out[name] = dict(erreur="aucun segment continu d'une seconde")
            continue
        flat = values.copy()
        for a, b in parts:
            flat[a:b] = analysis.detrend(values[a:b], fps, 1.2)
        inside = np.concatenate([flat[a:b] for a, b in parts])
        out[name] = dict(frequence_dominante_Hz=round(_dominant(flat, parts, fps), 2),
                         amplitude_p95_p5_mm=round(float(np.percentile(inside, 95) - np.percentile(inside, 5)), 1),
                         images=len(inside))
    return out


def oscillation(project, result, pose):
    """Natural frequency and damping of each marker (damped oscillator)."""
    height, relative = _scaled(project, result)
    ranges = _ranges(project, result)
    return {name: analysis.fit(height, values, result["fps"], ranges) for name, values in relative.items()}


def cycles(project, result, pose):
    """Average motion over one jump or step; random noise cancels out."""
    height, relative = _scaled(project, result)
    fps, ranges = result["fps"], _ranges(project, result)
    spans = []
    for a, b in _parts(height, ranges, fps):
        wave = analysis.detrend(height[a:b], fps, 1.6)
        half = max(2, int(.2 * fps))
        tops = [i for i in range(half, len(wave) - half)
                if wave[i] == wave[i - half:i + half + 1].min() and wave[i] < 0]
        spans += [(a + i, a + j) for i, j in zip(tops, tops[1:]) if .25 * fps <= j - i <= 2 * fps]
    if len(spans) < 4:
        return dict(erreur="moins de quatre cycles complets", cycles=len(spans))
    out = dict(cycles=len(spans), periode_s=round(float(np.median([b - a for a, b in spans])) / fps, 2), points={})
    for name, values in relative.items():
        stack = np.array([np.interp(np.linspace(a, b, 50), np.arange(a, b + 1), values[a:b + 1])
                          for a, b in spans if np.isfinite(values[a:b + 1]).all()])
        if len(stack) < 4:
            out["points"][name] = dict(erreur="repère perdu sur trop de cycles")
            continue
        stack -= stack.mean(axis=1, keepdims=True)
        mean = stack.mean(axis=0)
        out["points"][name] = dict(
            cycles=len(stack), amplitude_moyenne_mm=round(float(np.ptp(mean)), 1),
            erreur_type_mm=round(float(np.median(stack.std(axis=0)) / np.sqrt(len(stack))), 1),
            repetabilite_pairs_impairs=round(float(np.corrcoef(stack[::2].mean(0), stack[1::2].mean(0))[0, 1]), 2),
            courbe_mm=[round(float(v), 2) for v in mean])
    return out


def surface(project, result, pose):
    """Apparent (projected) area of each region. Not a volume."""
    out = {}
    for name, track in result["tracks"].items():
        if "area_ratio" not in track:
            continue
        values = np.concatenate([track["area_ratio"][a:b] for a, b in _ranges(project, result)])
        values = values[np.isfinite(values)]
        if len(values):
            out[name] = dict(variation_surface_apparente_p5_p95=[round(float(np.percentile(values, q)), 3)
                                                                 for q in (5, 95)], images=len(values))
    return out or dict(erreur="aucune zone suivie")


def posture(project, result, pose):
    """Trunk lean and orientation from the pose alone."""
    if pose is None:
        raise ValueError("Ce moteur demande la pose")
    down, _ = body.trunk_axis(pose)
    lean = np.degrees(np.arctan2(down[:, 0], down[:, 1]))
    seen = body.orientation(pose)
    return dict(inclinaison_image_deg_p5_p95=[round(float(np.percentile(lean, q)), 1) for q in (5, 95)],
                part_des_vues={v: round(seen.count(v) / len(seen), 2) for v in ("face", "dos", "profil")},
                segments_stables=body.stable_segments(pose, result["fps"]))


ENGINES = {"ballottement": oscillation, "rebond": rebound, "cycle": cycles, "surface": surface, "pose": posture}


def analyse(project, result, names=None, pose=None):
    names = list(names or [n for n in ENGINES if n != "pose" or pose is not None])
    unknown = set(names) - set(ENGINES)
    if unknown:
        raise ValueError(f"Moteurs inconnus : {sorted(unknown)}")
    out = {}
    for name in names:
        try:
            out[name] = ENGINES[name](project, result, pose)
        except ValueError as error:
            out[name] = dict(erreur=str(error))
    return dict(echelle_mm_par_px=project.mm_per_px or None, echelle=project.scale_source,
                mouvement_corrige_par_la_pose=pose is not None, moteurs=out,
                note="Fréquence et amortissement ne dépendent pas de l'échelle ; les millimètres, si.")

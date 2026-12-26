"""Measurement engines, chosen according to the effect being studied."""
import numpy as np

from . import analysis, body, cadence, joints


def _ranges(project, result):
    return [tuple(s) for s in project.segments] or [(0, result["count"])]


def _scaled(project, result, axis="vertical"):
    if not project.mm_per_px > 0:
        raise ValueError("Définissez l'échelle")
    height, relative = analysis.relative_motion(result, project.mm_per_px, axis)
    return height, {name: analysis.fill_gaps(v) for name, v in relative.items()}


def _parts(values, ranges, fps, minimum=1.0):
    out = []
    for first, last in ranges:
        for a, b in analysis.runs(np.isfinite(values[first:last]), int(minimum * fps)):
            out.append((a + first, b + first))
    return out


def _dominant(values, parts, fps, low=.5):
    high = analysis.max_frequency(fps)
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
    """Natural frequency and damping of each marker (damped oscillator), both axes."""
    ranges, out = _ranges(project, result), {}
    for axis, suffix in (("vertical", ""), ("lateral", " (latéral)")):
        moved, relative = _scaled(project, result, axis)
        for name, values in relative.items():
            out[name + suffix] = analysis.fit(moved, values, result["fps"], ranges)
    return out


def _spans(height, ranges, fps):
    """[top, next top] frame pairs of the reference: one jump or step each."""
    spans = []
    for a, b in _parts(height, ranges, fps):
        wave = analysis.detrend(height[a:b], fps, 1.6)
        half = max(2, int(.2 * fps))
        tops = [i for i in range(half, len(wave) - half)
                if wave[i] == wave[i - half:i + half + 1].min() and wave[i] < 0]
        spans += [(a + i, a + j) for i, j in zip(tops, tops[1:]) if .25 * fps <= j - i <= 2 * fps]
    return spans


def cycles(project, result, pose):
    """Average motion over one jump or step; random noise cancels out."""
    height, relative = _scaled(project, result)
    fps, ranges = result["fps"], _ranges(project, result)
    spans = _spans(height, ranges, fps)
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
            repetabilite_pairs_impairs=analysis._correlation(stack[::2].mean(0), stack[1::2].mean(0)),
            courbe_mm=[round(float(v), 2) for v in mean])
    return out


def lowpass(values, fps, cutoff=6.0, order=4):
    """Zero-phase Butterworth magnitude, applied in frequency (mirrored ends)."""
    pad = min(len(values) - 1, int(fps))
    padded = np.pad(values, pad, "reflect", reflect_type="odd")
    frequency = np.fft.rfftfreq(len(padded), 1 / fps)
    gain = 1 / (1 + (frequency / cutoff) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(padded) * gain, len(padded))[pad:pad + len(values)]


def amplitudes(project, result, pose):
    """Peak-to-valley per cycle and peak acceleration, comparable to motion-capture studies."""
    fps, ranges = result["fps"], _ranges(project, result)
    axes = {axis: _scaled(project, result, name) for axis, name in (("SI", "vertical"), ("ML", "lateral"))}
    spans = _spans(axes["SI"][0], ranges, fps)
    if not spans:
        return dict(erreur="aucun cycle complet")
    out = dict(cycles=len(spans), cadence_par_min=round(60 * fps / float(np.median([b - a for a, b in spans]))),
               points={})
    parts = _parts(axes["SI"][0], ranges, fps)
    for name in axes["SI"][1]:
        item = {}
        for axis, (moved, relative) in axes.items():
            values = relative[name]
            peaks = [np.ptp(values[a:b + 1]) for a, b in spans if np.isfinite(values[a:b + 1]).all()]
            if not peaks:
                item[axis] = dict(erreur="repère perdu")
                continue
            absolute = moved + values  # marker position in the camera-compensated image
            raw, filtered = [], []
            for a, b in parts:
                for first, last in analysis.runs(np.isfinite(absolute[a:b]), int(fps)):
                    segment = absolute[a + first:a + last] / 1000
                    raw.append(analysis.second_derivative(segment, fps, .033))
                    filtered.append(np.gradient(np.gradient(lowpass(segment, fps))) * fps * fps)
            entry = dict(creux_a_crete_mm=round(float(np.mean(peaks)), 1), ecart_type_mm=round(float(np.std(peaks)), 1),
                         cycles=len(peaks))
            for key, data in (("acceleration_max_g_brute", raw), ("acceleration_max_g_filtre_6Hz", filtered)):
                if data:
                    entry[key] = round(float(np.percentile(np.abs(np.concatenate(data)), 98)) / 9.81, 2)
            item[axis] = entry
        out["points"][name] = item
    out["note"] = ("SI et ML sont des projections dans l'image ; l'accélération maximale est le 98e centile. "
                   "La valeur filtrée reproduit le passe-bas à 6 Hz courant en capture de mouvement.")
    return out


JOINTS = {"epaule_g": 11, "epaule_d": 12, "coude_g": 13, "coude_d": 14, "hanche_g": 23, "hanche_d": 24,
          "genou_g": 25, "genou_d": 26}


def geometry(project, result, pose):
    """Projected distances from each marker to the joints and to the other markers."""
    if not project.mm_per_px > 0:
        raise ValueError("Définissez l'échelle")
    positions = {name: t["position"] for name, t in result["tracks"].items()}
    perspective = result.get("perspective", np.ones(result["count"]))
    keep = np.zeros(result["count"], bool)
    for a, b in _ranges(project, result):
        keep[a:b] = True

    def summary(a, b):
        values = (np.linalg.norm(a - b, axis=1) * perspective * project.mm_per_px)[keep]
        values = values[np.isfinite(values)]
        if not len(values):
            return None
        low, mid, high = np.percentile(values, (5, 50, 95))
        return dict(mediane_mm=round(float(mid), 1), p5_mm=round(float(low), 1), p95_mm=round(float(high), 1),
                    allongement_p95_p5_pct=round(float(100 * (high - low) / mid), 1) if mid > 0 else None)

    names = list(positions)
    out = dict(entre_reperes={f"{a}–{b}": summary(positions[a], positions[b])
                              for i, a in enumerate(names) for b in names[i + 1:]})
    if pose is not None:
        joints = body.landmarks(pose)
        out["aux_articulations"] = {name: {joint: summary(positions[name], joints[:, i]) for joint, i in JOINTS.items()}
                                    for name in names}
    out["note"] = "Distances projetées : une rotation du corps les fait varier sans que la peau s'allonge."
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
                segments_analyse=project.segments,
                suggestions_face_dos=body.stable_segments(pose, result["fps"]))


def articulations(project, result, pose):
    """Displacement of each marker against the angle of the shoulders, elbows, hips and knees."""
    return joints.coupling(project, result, pose, _ranges(project, result))


def relief(project, result, pose):
    """Curvature at each marker, and tilt of the surface against the reference marks."""
    out = {}
    for name, track in result["tracks"].items():
        for key in ("courbure", "inclinaison_deg"):
            if key in track:
                values = np.concatenate([track[key][a:b] for a, b in _ranges(project, result)])
                values = values[np.isfinite(values)]
                if len(values):
                    low, mid, high = np.percentile(values, (5, 50, 95))
                    out.setdefault(name, {})[key] = dict(mediane=round(float(mid), 2), p5=round(float(low), 2),
                                                         p95=round(float(high), 2), images=len(values))
    if not out:
        raise ValueError("Importez d'abord la courbure (.npz) calculée par l'atelier")
    out["images_par_s"] = result["courbure_images_par_s"]
    out["note"] = "Courbure : positif bombé, négatif creux, unité 1/taille de la personne. Une seule vue."
    return out


def camera(project, result, pose):
    """Camera motion in the image plane: travel, rotation, zoom. Not metres."""
    check = result.get("camera_check")
    if "camera_lost" not in result:
        if check is None:
            raise ValueError("Aucun repère suivi")
        verdict = {"fixe": "caméra déclarée fixe", "auto": "caméra fixe, rien à compenser"}[check["choix"]]
        if check["fixe"] is None:
            verdict += " ; décor trop peu visible pour le vérifier"
        elif check["choix"] == "fixe":
            verdict += ", et c'est bien le cas" if check["fixe"] else (
                f", MAIS le décor bouge de {check['deplacement_max_px']:.0f} px : choisir « automatique » ou « en mouvement »")
        return dict(check, verdict=verdict)
    matrices, (width, height) = result["camera"], result["size"]
    centre = np.array((width / 2, height / 2))
    travel = np.linalg.norm(matrices[:, :2, :2] @ centre + matrices[:, :2, 2] - centre, axis=1)
    turn = np.degrees(np.arctan2(matrices[:, 1, 0], matrices[:, 0, 0]))
    zoom = np.sqrt(np.abs(np.linalg.det(matrices[:, :2, :2])))
    lost = len(result["camera_lost"])
    out = dict(deplacement_max_px=round(float(travel.max()), 1), rotation_max_deg=round(float(np.abs(turn).max()), 2),
               zoom=[round(float(zoom.min()), 3), round(float(zoom.max()), 3)], images_sans_decor=lost)
    if lost > .1 * max(len(matrices) - 1, 1):
        out["verdict"] = "décor trop peu visible : mouvement de caméra incertain"
    else:
        still = travel.max() < .005 * width and np.abs(turn).max() < .3 and np.abs(zoom - 1).max() < .005
        out["verdict"] = "caméra fixe" if still else "caméra mobile, compensée"
    if check:
        out["choix"] = check["choix"]
    return out


ENGINES = {"ballottement": oscillation, "rebond": rebound, "cycle": cycles, "amplitudes": amplitudes,
           "geometrie": geometry, "surface": surface, "pose": posture,
           "articulations": articulations, "courbure": relief, "camera": camera}


def analyse(project, result, names=None, pose=None):
    names = list(names or [n for n in ENGINES if (n not in ("pose", "articulations") or pose is not None) and
                          (n != "courbure" or "courbure_images_par_s" in result)])
    unknown = set(names) - set(ENGINES)
    if unknown:
        raise ValueError(f"Moteurs inconnus : {sorted(unknown)}")
    out, timing = {}, cadence.report(result)
    project, result, pose = cadence.uniform(project, result, pose)
    for name in names:
        try:
            out[name] = ENGINES[name](project, result, pose)
        except ValueError as error:
            out[name] = dict(erreur=str(error))
    return dict(echelle_mm_par_px=project.mm_per_px or None, echelle=project.scale_source,
                mouvement_corrige_par_la_pose=pose is not None, cadence=timing, moteurs=out,
                note="Fréquence et amortissement ne dépendent pas de l'échelle ; les millimètres, si.")

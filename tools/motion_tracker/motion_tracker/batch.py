"""Queue of tests, on one video or several: one folder each, and a table to compare them."""
import csv
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import engine, engines, export

COLUMNS = ("test", "video", "extrait", "sujet", "reglages", "repere", "images_par_s", "frequence_Hz", "amortissement",
           "part_expliquee", "amplitude_mm", "articulation", "mm_pour_10_deg", "remarque")


@dataclass
class Test:
    """One tracking with its settings. The same clip can be queued several times with different ones."""
    project: engine.Project
    clip: engine.Clip = None  # None: the whole video
    engines: list = None  # None: all that apply
    camera: str = ""  # "auto", "fixe" or "mobile"; empty: the project's choice
    tapir: str = ""
    pose_model: str = ""
    curvature: str = ""
    auto_segments: bool = False
    sports2d: bool = False
    external: list = field(default_factory=list)

    @property
    def name(self):
        return self.clip.name if self.clip else Path(self.project.video).stem

    @property
    def settings(self):
        return " + ".join(["TAPIR" if self.tapir else "suivi standard", "pose" if self.pose_model else "sans pose",
                           {"auto": "caméra automatique", "fixe": "caméra fixe", "mobile": "caméra en mouvement"}[
                               self.camera or self.project.camera]]
                          + (["courbure"] if self.curvature else [])
                          + (["trois marques"] if self.project.frame == "marques" else [])
                          + [" ".join(self.engines) if self.engines else "tous les moteurs"])

    def label(self):
        return f"{Path(self.project.video).name} · {self.clip.name if self.clip else 'toute la vidéo'} · {self.settings}"


def tests_of(project, **settings):
    """One test per clip, or a single one for a project without clips."""
    return [Test(project, clip, **settings) for clip in project.clips or [None]]


def run(test, out, cache=None):
    """Track, analyse and export one test into the existing folder `out`. Returns the exported data."""
    cache = {} if cache is None else cache
    first, last = (test.clip.first, test.clip.last) if test.clip else (0, None)
    key = (str(test.project.video), first, last)
    if cache.get("key") != key:  # only the last video is kept: frames are heavy
        cache.clear()
        cache["frames"] = engine.load_video(test.project.video, first=first, last=last, with_times=True)
        cache["key"] = key
    frames, fps, times = cache["frames"]
    project = test.project.part(first, last) if test.clip else replace(test.project, segments=list(test.project.segments))
    project.camera = test.camera or project.camera
    fps = project.fps or fps  # real capture rate, for the pose, the segments and the analysis
    pose = None
    if test.pose_model:
        from .body import stable_segments
        from .pose import detect, estimated_scale
        if cache.get("pose_key") != (str(test.pose_model), fps):
            cache["pose"], cache["pose_key"] = detect(project.video, test.pose_model, fps, first, last), (str(test.pose_model), fps)
        pose = cache["pose"]
        if not project.mm_per_px > 0:
            project.mm_per_px, project.scale_source = estimated_scale(pose), "estimee"
        if test.auto_segments and not project.segments:
            project.segments = stable_segments(pose, fps)
    result = engine.run(project, frames, fps, pose=pose, tapir_checkpoint=test.tapir or None, times=times)
    if test.curvature:
        from . import relief
        relief.attach(result, relief.load(test.curvature))
    blocks = list(test.external)
    if test.sports2d:
        from . import external
        blocks += external.load(external.run_sports2d(project.video, Path(out) / "sports2d"))
    data = export.payload(project, result, engines.analyse(project, result, test.engines, pose), pose, blocks, test.clip)
    data["settings"] = test.settings
    export.write_json(Path(out) / "tracks.json", data)
    export.write_csv(Path(out) / "tracks.csv", data)
    return data


def rows(number, test, data=None, error=""):
    """Lines of the comparison table: one per marker, or one with the error."""
    start = dict(test=number, video=Path(test.project.video).name, extrait=test.clip.name if test.clip else "",
                 sujet=test.clip.subject if test.clip else "", reglages=test.settings)
    if data is None:
        return [dict(start, remarque=error)]
    found, out = data["analysis"]["moteurs"], []
    timing = data["analysis"]["cadence"]
    for name, track in data["tracks"].items():
        if track["role"] == "reference":
            continue
        line, notes = dict(start, repere=name, images_par_s=timing["images_par_s"]), []
        lost = sum(p is None for p in track["position_px"])
        if lost:
            notes.append(f"perdu sur {lost} image(s)")
        swing = found.get("ballottement", {}).get(name)
        if isinstance(swing, dict):
            line["part_expliquee"] = swing.get("part_expliquee")
            if swing.get("exploitable"):
                line.update(frequence_Hz=swing["frequence_Hz"], amortissement=swing["amortissement"])
            else:  # a number here would be read as a measurement
                notes.append("oscillation non exploitable : " + swing.get("reason", ""))
        bounce = found.get("rebond", {}).get(name)
        if isinstance(bounce, dict):
            line["amplitude_mm"] = bounce.get("amplitude_p95_p5_mm")
        joint = found.get("articulations", {}).get(name)
        joint = joint.get("vertical_mm") if isinstance(joint, dict) else None
        if joint and joint.get("exploitable"):
            line.update(articulation=joint["articulation"], mm_pour_10_deg=joint["par_10_deg"])
            if "attention" in joint:
                notes.append(joint["attention"])
        errors = {}
        for key, value in found.items():
            if isinstance(value.get("erreur"), str):
                errors.setdefault(value["erreur"], []).append(key)
        notes += [f"{', '.join(keys)} : {message}" for message, keys in errors.items()]
        check = data.get("camera_check") or {}
        if check.get("choix") == "fixe" and check.get("fixe") is False:
            notes.append(f"caméra déclarée fixe, mais le décor bouge de {check['deplacement_max_px']:.0f} px")
        if "attention" in timing:
            notes.append(timing["attention"])
        out.append(dict(line, remarque=" ; ".join(notes)))
    return out or [dict(start, images_par_s=timing["images_par_s"], remarque="aucun repère à mesurer")]


def write_table(path, lines):
    with open(path, "w", newline="", encoding="utf-8-sig") as stream:  # the mark lets Excel read the accents
        writer = csv.DictWriter(stream, COLUMNS, restval="")
        writer.writeheader()
        writer.writerows({k: "" if v is None else v for k, v in line.items()} for line in lines)


def run_all(tests, out, say=lambda i, state: None, stopped=lambda: False):
    """Run the queue in order in `out`. A failing test is reported and does not stop the others.

    Returns the table and the number of failures; the table is rewritten after each test.
    """
    lines, failed, cache = [], 0, {}
    for i, test in enumerate(tests):
        if stopped():
            for k in range(i, len(tests)):
                say(k, "non lancé")
                lines += rows(k + 1, tests[k], error="non lancé")
            break
        say(i, "en cours")
        folder = Path(out) / f"{i + 1:02d}_{engine.file_name(test.name)}"
        try:
            folder.mkdir()
            lines += rows(i + 1, test, run(test, folder, cache))
            say(i, "terminé")
        except Exception as error:  # written in the table, never hidden
            failed += 1
            cache.clear()
            lines += rows(i + 1, test, error=f"{type(error).__name__}: {error}")
            say(i, f"échec : {error}")
        write_table(Path(out) / "comparaison.csv", lines)
    write_table(Path(out) / "comparaison.csv", lines)
    return lines, failed

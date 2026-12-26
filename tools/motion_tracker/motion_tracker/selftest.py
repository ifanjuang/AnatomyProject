"""Check an installation on synthetic images. No personal data is read or written."""
import argparse
import importlib.metadata
import json
import platform
import tempfile
from pathlib import Path

import cv2
import numpy as np

from . import analysis, engine, engines, export

FPS, FREQUENCY, DAMPING = 60.0, 4.5, .2


def synthetic_video(path, count=240):
    """A bouncing chest frame (three marks) and a soft mark hanging from it like an oscillator."""
    t = np.arange(count) / FPS
    height = 25 * np.sin(2 * np.pi * 2.0 * t)  # px, taken as mm
    soft = analysis.oscillator(analysis.second_derivative(height / 1000, FPS), FPS, FREQUENCY, DAMPING) * 1000
    noise = np.random.default_rng(0).integers(90, 200, (500, 320)).astype(np.float32)
    background = cv2.GaussianBlur(noise, (0, 0), 2)
    yy, xx = np.mgrid[0:500, 0:320]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (320, 500))
    if not writer.isOpened():
        raise RuntimeError("Cannot write a test video with this OpenCV build")
    marks = {"sternum": (160, 100), "cote_d": (120, 220), "cote_g": (200, 220), "mou": (230, 320)}
    for k in range(count):
        image = background.copy()
        for name, (x, y) in marks.items():
            y = y + height[k] + (soft[k] if name == "mou" else 0)
            image -= 90 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 4.0 ** 2))
        writer.write(cv2.cvtColor(np.clip(image, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR))
    writer.release()
    return marks


def run(folder):
    video = Path(folder) / "selftest.avi"
    marks = synthetic_video(video)
    tracks = [engine.Track(n, "point" if n == "mou" else "reference", {0: list(p)}, True) for n, p in marks.items()]
    project = engine.Project(str(video), tracks, mm_per_px=1.0, scale_source="mesuree", frame="marques")
    result = engine.run(project)
    report = engines.analyse(project, result, ["ballottement"])["moteurs"]["ballottement"]["mou"]
    export.write_json(Path(folder) / "tracks.json", export.payload(project, result))
    return report


def versions():
    out = dict(python=platform.python_version(), system=f"{platform.system()} {platform.release()}")
    for package in ("numpy", "opencv-contrib-python", "PySide6", "mediapipe", "torch", "sports2d"):
        try:
            out[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            out[package] = None
    return out


def main():
    parser = argparse.ArgumentParser(prog="motion_tracker.selftest", description=__doc__)
    parser.add_argument("--out", type=Path, help="write selftest_report.json here")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        try:
            report = run(folder)
            ok = bool(report["exploitable"] and abs(report["frequence_Hz"] - FREQUENCY) <= .25
                      and abs(report["amortissement"] - DAMPING) <= .1)
            data = dict(ok=ok, attendu=dict(frequence_Hz=FREQUENCY, amortissement=DAMPING), obtenu=report)
        except Exception as error:  # the report must say what broke on the user's machine
            data = dict(ok=False, erreur=f"{type(error).__name__}: {error}")
    data["versions"] = versions()
    text = json.dumps(data, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "selftest_report.json").write_text(text + "\n", encoding="utf-8")
    return 0 if data["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

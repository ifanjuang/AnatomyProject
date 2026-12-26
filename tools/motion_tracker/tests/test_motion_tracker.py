import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from motion_tracker import analysis, body, engine, engines, export, external, selftest  # noqa: E402

FPS = 60.0


def synthetic(count=240, frequency=4.5, damping=.2):
    """Frames with a bouncing 'thorax' mark and a mark hanging from it like an oscillator."""
    import cv2
    t = np.arange(count) / FPS
    height = 25 * np.sin(2 * np.pi * 2.0 * t)  # px, 1 mm per px
    soft = analysis.oscillator(analysis.second_derivative(height / 1000, FPS), FPS, frequency, damping) * 1000
    rng = np.random.default_rng(0)
    texture = cv2.GaussianBlur(rng.integers(90, 200, (500, 320)).astype(np.float32), (0, 0), 2)
    frames = []
    for k in range(count):
        image = texture.copy()  # fixed background: the camera does not move
        for x, y in ((100, 150 + height[k]), (200, 300 + height[k] + soft[k])):
            yy, xx = np.mgrid[0:500, 0:320]
            image -= 90 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 4.0 ** 2))
        frames.append(np.clip(image, 0, 255).astype(np.uint8))
    return frames, soft


class MotionTrackerTests(unittest.TestCase):
    def project(self):
        return engine.Project("synthetic.mp4", [
            engine.Track("thorax", "reference", {0: [100, 150]}, True),
            engine.Track("mou", "point", {0: [200, 300]}, True)], mm_per_px=1.0, scale_source="mesuree")

    def test_tracking_and_fit_recover_a_known_oscillator(self):
        frames, soft = synthetic()
        project = self.project()
        result = engine.run(project, frames, FPS)
        _, relative = analysis.relative_motion(result, 1.0)
        measured = relative["mou"] - np.nanmean(relative["mou"])
        self.assertTrue(np.isfinite(measured).all())
        self.assertLess(np.sqrt(np.mean((measured - (soft - soft.mean())) ** 2)), 1.0)
        report = engines.analyse(project, result, ["ballottement"])["moteurs"]["ballottement"]["mou"]
        self.assertTrue(report["exploitable"], report)
        self.assertLessEqual(abs(report["frequence_Hz"] - 4.5), .25)
        self.assertLessEqual(abs(report["amortissement"] - .2), .1)

    def test_short_impacts_and_high_frequencies_are_recovered(self):
        rng = np.random.default_rng(0)
        fine = np.arange(6 * 2400) / 2400
        push = np.where(fine % (1 / 2.2) < .08, 3 * 9.81 * np.sin(np.pi * (fine % (1 / 2.2)) / .08), 0.0)
        speed = np.cumsum(push - push.mean()) / 2400
        height = np.cumsum(speed - speed.mean()) / 2400
        acceleration = np.gradient(np.gradient(height)) * 2400 ** 2
        for fps, frequency, damping, tolerance in ((60, 5.25, .25, .25), (120, 15.0, .3, 1.5)):
            response = analysis.oscillator(acceleration, 2400, frequency, damping, substeps=2)
            index = (np.arange(6 * fps) * 2400 / fps).astype(int)
            noisy = lambda signal: signal[index] * 1000 + rng.normal(0, .2, len(index))
            report = analysis.fit(noisy(height - height.mean()), noisy(response), fps, [(0, len(index))])
            self.assertLessEqual(abs(report["frequence_Hz"] - frequency), tolerance, report)
            self.assertTrue(report["exploitable"], report)

    def test_search_range_follows_frame_rate(self):
        self.assertEqual(analysis.frequencies(30)[-1], 10.0)
        self.assertEqual(analysis.frequencies(60)[-1], 15.0)
        self.assertEqual(analysis.frequencies(240)[-1], 30.0)

    def test_constant_signal_gives_a_json_safe_report(self):
        t = np.arange(600) / 60
        height = 50 * np.sin(2 * np.pi * 2 * t)
        for segments in ([(0, 600)], [(0, 300), (300, 600)]):
            report = analysis.fit(height, np.zeros(600), 60, segments)
            json.dumps(report, allow_nan=False)
            self.assertFalse(report["exploitable"])

    def test_reference_height_follows_a_tilted_body_axis(self):
        n, angle = 120, np.radians(30)
        down = np.array((np.sin(angle), np.cos(angle)))
        travel = 40 * np.sin(2 * np.pi * np.arange(n) / 60)  # pixels, along the body
        centre = np.array((300.0, 200.0)) + travel[:, None] * down
        result = dict(origin=centre, marks_down=np.tile(down, (n, 1)), camera=np.tile(np.eye(3), (n, 1, 1)),
                      tracks=dict(r=dict(role="reference", position=centre),
                                  p=dict(role="point", position=centre + 10 * down)))
        moved, relative = analysis.relative_motion(result, 1.0)
        np.testing.assert_allclose(moved - moved[0], travel, atol=1e-6)
        np.testing.assert_allclose(relative["p"], 10, atol=1e-6)
        sideways = analysis.relative_motion(result, 1.0, "lateral")[0]
        np.testing.assert_allclose(sideways - sideways[0], 0, atol=1e-6)

    def test_lost_point_is_not_guessed(self):
        frames, _ = synthetic(60)
        frames[30:] = [np.full_like(frames[0], 128)] * 30
        position, _ = engine.track_point(frames, {0: [200, 300]})
        self.assertTrue(np.isnan(position[35:]).all())

    def test_camera_motion_is_removed_from_reference_height(self):
        frames, _ = synthetic(90)
        shifted = [np.roll(f, k // 3, axis=1) for k, f in enumerate(frames)]  # slow horizontal pan
        result = engine.run(self.project(), shifted, FPS)
        self.assertAlmostEqual(result["camera"][-1][0, 2], 89 // 3, delta=1.5)
        self.assertLess(abs(result["camera"][-1][1, 2]), 1.0)

    def test_region_reports_stable_apparent_area(self):
        frames, _ = synthetic(60)
        position, area = engine.track_region(frames, {0: [[40, 40], [120, 40], [120, 100], [40, 100]]})
        self.assertTrue(np.isfinite(position).all())
        np.testing.assert_allclose(area, 1, atol=.03)

    def test_project_and_export_roundtrip(self):
        frames, _ = synthetic(120)
        project = self.project()
        with tempfile.TemporaryDirectory() as folder:
            project.video = str(Path(folder) / "private" / "clip.mp4")
            project.save(Path(folder) / "p.json")
            self.assertEqual(engine.Project.load(Path(folder) / "p.json"), project)
            result = engine.run(project, frames, FPS)
            data = export.payload(project, result, engines.analyse(project, result))
            export.write_json(Path(folder) / "t.json", data)
            export.write_csv(Path(folder) / "t.csv", data)
            text = (Path(folder) / "t.json").read_text(encoding="utf-8")
            self.assertEqual(json.loads(text)["video"], "clip.mp4")
            self.assertNotIn("private", text)
            self.assertEqual(len((Path(folder) / "t.csv").read_text().splitlines()), 1 + 2 * 120)

    def test_engines_report_rebound_and_cycles(self):
        frames, _ = synthetic(240)
        project = self.project()
        result = engine.run(project, frames, FPS)
        report = engines.analyse(project, result, ["rebond", "cycle", "surface"])["moteurs"]
        self.assertAlmostEqual(report["rebond"]["reference"]["frequence_dominante_Hz"], 2.0, delta=.15)
        self.assertGreaterEqual(report["cycle"]["cycles"], 4)
        self.assertGreater(report["cycle"]["points"]["mou"]["repetabilite_pairs_impairs"], .95)
        self.assertIn("erreur", report["surface"])


class NewOutputTests(unittest.TestCase):
    def test_selftest_runs_end_to_end(self):
        with tempfile.TemporaryDirectory() as folder:
            report = selftest.run(folder)
        self.assertTrue(report["exploitable"], report)
        self.assertLessEqual(abs(report["frequence_Hz"] - selftest.FREQUENCY), .25)

    def test_three_mark_frame_follows_a_tilted_body(self):
        angle = np.radians(20)
        down = np.array((np.sin(angle), np.cos(angle)))
        across = np.array((down[1], -down[0]))
        apex = np.tile((160.0, 100.0), (5, 1))
        base = apex + 120 * down
        marked = apex + 80 * down + 40 * across
        for references in ([apex, base - 30 * across, base + 30 * across],
                           [base, apex - 30 * across, apex + 30 * across]):  # sternum or sacrum
            origin, axis = engine.marks_frame(references)
            np.testing.assert_allclose(axis, np.tile(down, (5, 1)), atol=1e-9)
        result = dict(tracks={"a": dict(role="reference", position=apex), "p": dict(role="point", position=marked)},
                      camera=np.repeat(np.eye(3)[None], 5, axis=0))
        result["origin"], result["marks_down"] = engine.marks_frame([apex, base - 30 * across, base + 30 * across])
        for axis, expected in (("vertical", 80), ("lateral", 40)):
            np.testing.assert_allclose(analysis.relative_motion(result, 1.0, axis)[1]["p"], expected)

    def test_frame_rate_override(self):
        frames, _ = synthetic(30)
        project = MotionTrackerTests.project(None)
        project.fps = 120.0
        self.assertEqual(engine.run(project, frames, FPS)["fps"], 120.0)

    def test_amplitudes_and_geometry_on_known_motion(self):
        frames, soft = synthetic(240)
        project = MotionTrackerTests.project(None)
        result = engine.run(project, frames, FPS)
        report = engines.analyse(project, result, ["amplitudes", "geometrie"])["moteurs"]
        item = report["amplitudes"]["points"]["mou"]
        self.assertAlmostEqual(report["amplitudes"]["cadence_par_min"], 120, delta=4)
        self.assertAlmostEqual(item["SI"]["creux_a_crete_mm"], np.ptp(soft[60:180]), delta=1.5)
        self.assertLess(item["ML"]["creux_a_crete_mm"], 1.0)
        pair = report["geometrie"]["entre_reperes"]["thorax–mou"]
        self.assertAlmostEqual(pair["mediane_mm"], np.hypot(100, 150), delta=8)

    def test_lowpass_keeps_slow_and_removes_fast(self):
        t = np.arange(600) / 120
        slow, fast = np.sin(2 * np.pi * 1.5 * t), np.sin(2 * np.pi * 20 * t)
        np.testing.assert_allclose(engines.lowpass(slow + fast, 120)[60:-60], slow[60:-60], atol=.02)

    def test_reads_opensim_mot_and_trc(self):
        with tempfile.TemporaryDirectory() as folder:
            mot, trc = Path(folder) / "a.mot", Path(folder) / "a.trc"
            mot.write_text("Coordinates\ninDegrees=yes\nendheader\ntime\tright knee\n0\t10\n0.1\t\n")
            trc.write_text("PathFileType\t4\t(X/Y/Z)\ta.trc\nDataRate\tUnits\n60\tpx\n"
                           "Frame#\tTime\tHip\t\t\n\t\tX1\tY1\tZ1\n1\t0.0\t5\t6\t0\n")
            angles, markers = external.load([mot, trc])
            self.assertEqual(angles["columns"]["right knee"], [10.0, None])
            self.assertTrue(angles["degrees"])
            self.assertEqual(markers["markers"]["Hip"], [[5.0, 6.0, 0.0]])
            self.assertEqual(markers["units"], "px")


def synthetic_pose(offsets, facing=1.0):
    """A standing body whose landmarks move by `offsets` (n, 2); facing=-1 shows the back."""
    base = np.zeros((33, 2))
    for joint, xy in {11: (60, 100), 12: (-60, 100), 23: (40, 300), 24: (-40, 300),
                      25: (40, 420), 26: (-40, 420), 13: (90, 200), 14: (-90, 200)}.items():
        base[joint] = (160 + facing * xy[0], xy[1])
    world = np.zeros((33, 3))
    world[23], world[24] = (.1 * facing, 0, 0), (-.1 * facing, 0, 0)
    return dict(landmarks_px=[(base + o).tolist() for o in offsets],
                landmarks_world_m=[world.tolist()] * len(offsets))


class BodyFrameTests(unittest.TestCase):
    def test_pose_stabilised_tracking_follows_a_large_move(self):
        import cv2
        rng = np.random.default_rng(1)
        person = cv2.GaussianBlur(rng.integers(60, 200, (500, 320)).astype(np.float32), (0, 0), 2)
        offsets = np.stack((np.zeros(60), 80 * np.sin(np.linspace(0, 6 * np.pi, 60))), axis=1)
        frames = [np.clip(cv2.warpAffine(person, np.float32([[1, 0, 0], [0, 1, o[1]]]), (320, 500),
                                         borderMode=cv2.BORDER_REFLECT), 0, 255).astype(np.uint8) for o in offsets]
        project = engine.Project("x.mp4", [engine.Track("p", "point", {0: [170, 200]})])
        result = engine.run(project, frames, FPS, compensate_camera=False, pose=synthetic_pose(offsets))
        expected = np.array([170, 200]) + offsets
        self.assertLess(np.nanmax(np.linalg.norm(result["tracks"]["p"]["position"] - expected, axis=1)), 2.0)
        self.assertEqual(result["tracks"]["p"]["segment"], "tronc")

    def test_orientation_suggestions_and_segments(self):
        still = np.zeros((90, 2))
        front, back = synthetic_pose(still), synthetic_pose(still, -1.0)
        self.assertEqual(body.orientation(front)[0], "face")
        self.assertEqual(body.orientation(back)[0], "dos")
        self.assertEqual(body.stable_segments(front, FPS), [[0, 90]])
        seen = body.suggest(front, 0)
        self.assertIn("nombril", seen)
        self.assertGreater(np.mean(seen["sein_g"][1], axis=0)[0], 160)  # subject's left is image right
        behind = body.suggest(back, 0)
        self.assertIn("fesse_g", behind)
        self.assertLess(np.mean(behind["fesse_g"][1], axis=0)[0], 160)
        self.assertEqual(body.nearest_segment(front, 0, np.array([200, 400])), "cuisse_g")


class ClipTests(unittest.TestCase):
    """A clip is tracked exactly like a video cut to the same frames."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.video = Path(cls.folder.name) / "essai.avi"
        cls.marks = selftest.synthetic_video(cls.video, 240)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def project(self):
        frames, _ = engine.load_video(self.video)
        whole = engine.Project(str(self.video), [
            engine.Track(n, "point" if n == "mou" else "reference", {0: list(p)}, True) for n, p in self.marks.items()],
            segments=[[10, 200]], mm_per_px=1.0, scale_source="mesuree", frame="marques")
        found = engine.run(whole, frames, FPS)["tracks"]
        for track in whole.tracks:
            track.seeds[100] = found[track.name]["position"][100].tolist()
        whole.clips = [engine.Clip("Saut 1", 90, 210, "S01", "prise A"), engine.Clip("Repos", 0, 60)]
        return whole, found

    def test_range_is_read_exactly(self):
        frames, _ = engine.load_video(self.video)
        part, fps = engine.load_video(self.video, max_frames=60, first=90, last=150)
        self.assertEqual((len(part), fps), (60, FPS))
        np.testing.assert_array_equal(part[0], frames[90])
        np.testing.assert_array_equal(part[-1], frames[149])
        self.assertEqual(engine.video_info(self.video), (240, FPS))
        with self.assertRaises(ValueError):
            engine.load_video(self.video, first=500, last=510)

    def test_clip_gives_the_same_positions_as_the_whole_video(self):
        project, whole = self.project()
        part = project.part(90, 210)
        self.assertEqual((part.segments, part.tracks[0].seeds.keys()), ([[0, 110]], {10}))
        self.assertEqual(sorted(project.tracks[0].seeds), [0, 100])
        frames, _ = engine.load_video(self.video, first=90, last=210)
        cut = engine.run(part, frames, FPS)
        for name, track in cut["tracks"].items():
            np.testing.assert_allclose(track["position"], whole[name]["position"][90:210], atol=.5)  # marks are re-centred at the new start
        with self.assertRaisesRegex(ValueError, "mou"):
            project.part(200, 240)

    def test_clips_are_checked_and_saved(self):
        for wrong in (dict(name=" "), dict(first=5, last=5), dict(subject="Prenom Nom"), dict(first=-1)):
            with self.assertRaises(ValueError):
                engine.Clip(**{**dict(name="a", first=0, last=9), **wrong})
        project, _ = self.project()
        path = Path(self.folder.name) / "projet.json"
        project.save(path)
        self.assertEqual(engine.Project.load(path), project)
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["clips"]  # projects saved before clips existed
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(engine.Project.load(path).clips, [])
        data["clips"] = [dict(name="a", first=0, last=9)] * 2
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            engine.Project.load(path)

    def test_command_line_exports_every_clip(self):
        project, _ = self.project()
        project.clips.append(engine.Clip("Sans repère", 220, 240))
        path, out = Path(self.folder.name) / "p.json", Path(self.folder.name) / "sortie"
        project.save(path)
        done = subprocess.run([sys.executable, "-m", "motion_tracker", "--project", str(path), "--out", str(out),
                               "--engines", "rebond"], cwd=Path(__file__).resolve().parents[1], capture_output=True)
        self.assertEqual(done.returncode, 1, done.stderr)  # the third clip has no mark and is reported
        data = json.loads((out / "01_Saut_1" / "tracks.json").read_text(encoding="utf-8"))
        self.assertEqual(data["clip"], dict(name="Saut 1", first=90, last=210, subject="S01", detail="prise A",
                                            start_s=1.5, end_s=3.5))
        self.assertEqual((data["frames"], len(data["tracks"]["mou"]["position_px"])), (120, 120))
        self.assertTrue((out / "02_Repos" / "tracks.csv").is_file())

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 absent")
    def test_window_clips(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from motion_tracker.ui import Window
        app, window, said = QApplication.instance() or QApplication([]), Window(), []
        window.fail = said.append
        project, _ = self.project()
        project.clips = []
        window.load(project)
        self.addCleanup(window.capture.release)
        window.move_range(90, 210, 90)
        window.add_clip()
        self.assertEqual((len(said), project.clips), (1, []))  # a name is required
        window.clip_name.setText("Saut")
        window.clip_subject.setText("S01")
        window.clip_detail.setText("prise A")
        window.add_clip()
        self.assertEqual(project.clips, [engine.Clip("Saut", 90, 210, "S01", "prise A")])
        window.track()
        window.worker.wait()
        app.processEvents()
        self.assertEqual(window.result["count"], 120)
        window.slider.setValue(150)
        self.assertEqual(window.plot.cursor, 60)
        self.assertEqual(window.report_data()["moteurs"].keys(), {"ballottement", "rebond"})
        window.slider.setValue(209)
        window.advance()
        self.assertEqual(window.slider.value(), 90)
        window.whole_video()
        self.assertEqual((window.first, window.last, window.result), (0, 240, None))
        window.clips.setCurrentRow(0)
        window.open_clip()
        self.assertEqual((window.first, window.last, window.active_clip().name), (90, 210, "Saut"))
        window.remove_clip()
        self.assertEqual((said[1:], project.clips), ([], []))


if __name__ == "__main__":
    unittest.main()

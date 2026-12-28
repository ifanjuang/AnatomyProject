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
from motion_tracker import analysis, batch, body, cadence, engine, engines, export, external, joints, relief, selftest, takes  # noqa: E402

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

    def test_pose_gap(self):
        pose = synthetic_pose(np.zeros((60, 2)))
        pose["landmarks_world_m"][29] = None
        self.assertEqual(body.stable_segments(pose, 60), [[0, 60]])
        pose["landmarks_world_m"][25:35] = [None] * 10
        self.assertEqual(body.stable_segments(pose, 60), [])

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


def bent_pose(arm, leg):
    """A body whose left arm and left leg open by the given angles (degrees); the right side is still."""
    out = dict(landmarks_px=[], landmarks_world_m=[])
    for a, b in zip(np.radians(arm), np.radians(leg)):
        p = np.zeros((33, 3))
        p[11], p[12], p[23], p[24] = (.18, -.5, 0), (-.18, -.5, 0), (.1, 0, 0), (-.1, 0, 0)
        trunk = np.array((-.08, .5, 0)) / np.hypot(.08, .5)
        side = np.array((trunk[1], -trunk[0], 0))
        p[13] = p[11] + .3 * (np.cos(a) * trunk + np.sin(a) * side)
        p[15] = p[13] + .2 * (np.cos(a) * trunk + np.sin(a) * side)
        p[25] = p[23] + .4 * (-np.cos(b) * trunk + np.sin(b) * side)
        p[27] = p[25] + (0, .4, 0)
        p[14], p[16], p[26], p[28] = p[12] + (0, .3, 0), p[12] + (0, .5, 0), p[24] + (0, .4, 0), p[24] + (0, .8, 0)
        out["landmarks_world_m"].append(p.tolist())
        out["landmarks_px"].append((p[:, :2] * 400 + 400).tolist())
    return out


class JointTests(unittest.TestCase):
    def setUp(self):
        self.n = 480
        t = np.arange(self.n) / FPS
        self.arm = 80 + 50 * np.sin(2 * np.pi * .4 * t)
        self.leg = 140 + 30 * np.sin(2 * np.pi * .27 * t + 1)
        self.pose = bent_pose(self.arm, self.leg)
        delayed = np.interp(t - .1, t, self.arm)
        bounce = 2 * np.sin(2 * np.pi * 5.5 * t)
        noise = np.random.default_rng(0).normal(0, .5, (self.n, 2))
        ref = np.tile((100.0, 100.0), (self.n, 1))
        self.result = dict(fps=FPS, count=self.n, size=[800, 800], camera=np.repeat(np.eye(3)[None], self.n, 0), tracks={
            "os": dict(role="reference", position=ref),
            "haut": dict(role="point", position=ref + np.stack((noise[:, 0], 60 - .2 * delayed + bounce), 1)),
            "bas": dict(role="point", position=ref + np.stack((noise[:, 0], 90 + .3 * self.leg + noise[:, 1]), 1))})
        self.project = engine.Project("x.mp4", mm_per_px=1.0, scale_source="mesuree")

    def test_angles(self):
        found = joints.angles(self.pose, FPS)
        np.testing.assert_allclose(found["epaule_g"][10:-10], self.arm[10:-10], atol=1.5)
        np.testing.assert_allclose(found["hanche_g"][10:-10], self.leg[10:-10], atol=1.5)

    def test_each_marker_finds_its_joint(self):
        found = engines.analyse(self.project, self.result, ["articulations"], self.pose)["moteurs"]["articulations"]
        top, low = found["haut"]["vertical_mm"], found["bas"]["vertical_mm"]
        self.assertEqual((top["articulation"], low["articulation"]), ("epaule_g", "hanche_g"))
        self.assertTrue(top["exploitable"] and low["exploitable"])
        self.assertAlmostEqual(top["par_10_deg"], -2, delta=.2)
        self.assertAlmostEqual(low["par_10_deg"], 3, delta=.2)
        self.assertAlmostEqual(top["retard_ms"], 100, delta=35)
        self.assertAlmostEqual(top["reste_p95_p5"], 4, delta=.8)  # the bounce stays out of the curve
        self.assertFalse(found["haut"]["lateral_mm"]["exploitable"])  # noise only

    def test_nothing_is_claimed_when_the_joints_are_still(self):
        pose = bent_pose(np.full(self.n, 80.0), np.full(self.n, 140.0))
        found = engines.analyse(self.project, self.result, ["articulations"], pose)["moteurs"]["articulations"]
        self.assertIn("erreur", found["haut"]["vertical_mm"])
        self.assertIn("erreur", engines.analyse(self.project, self.result, ["articulations"])["moteurs"]["articulations"])

    def test_curvature_file_is_read_at_the_marker(self):
        times = np.arange(0, 8, .2)
        yy, xx = np.mgrid[0:200, 0:200]
        bend = np.repeat(np.where(yy < 40, 1.0, 3.0)[None], len(times), 0)
        angle = np.radians(np.where(yy < 40, 0, 30))
        normals = np.repeat(np.stack((np.sin(angle), 0 * angle, -np.cos(angle)), -1)[None], len(times), 0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.npz"
            np.savez(path, courbure=bend.astype(np.float16), normales=normals.astype(np.float16), instants_s=times + 2)
            data = relief.load(path)
            np.savez(path, alpha=bend)
            with self.assertRaises(ValueError):
                relief.load(path)
        self.result["file_times"] = 2 + np.arange(self.n) / FPS  # a clip that starts two seconds in
        relief.attach(self.result, data)
        found = engines.analyse(self.project, self.result, ["courbure"])["moteurs"]["courbure"]
        self.assertAlmostEqual(found["bas"]["courbure"]["mediane"], 3, delta=.01)
        self.assertAlmostEqual(found["os"]["courbure"]["mediane"], 1, delta=.01)
        self.assertAlmostEqual(found["bas"]["inclinaison_deg"]["mediane"], 30, delta=.1)
        self.result["file_times"] = 50 + np.arange(self.n) / FPS
        with self.assertRaises(ValueError):
            relief.attach(self.result, data)


class CadenceTests(unittest.TestCase):
    def test_uneven_phone_video_is_put_back_on_a_regular_clock(self):
        rng = np.random.default_rng(2)
        full = np.arange(720) / 60
        keep = np.r_[True, rng.random(718) > .12, True]  # dropped frames, as in real phone files
        times = full[keep]
        height = 20 * np.abs(np.sin(np.pi * 1.5 * full))
        soft = analysis.oscillator(analysis.second_derivative(height / 1000, 60.0), 60.0, 5.5, .3) * 1000
        n = len(times)
        ref = np.stack((np.full(n, 50.0), 100 + height[keep]), 1)
        fps, even = cadence.regular(times)
        self.assertFalse(even)
        result = dict(fps=fps, count=n, size=[400, 400], camera=np.repeat(np.eye(3)[None], n, 0), tracks={
            "os": dict(role="reference", position=ref),
            "mou": dict(role="point", position=ref + np.stack((np.zeros(n), 80 + soft[keep]), 1))})
        project = engine.Project("x.mp4", mm_per_px=1.0)
        without = engines.analyse(project, result, ["ballottement"])["moteurs"]["ballottement"]["mou"]
        result["times"] = times
        report = engines.analyse(project, result, ["ballottement"])
        found = report["moteurs"]["ballottement"]["mou"]
        self.assertLessEqual(abs(found["frequence_Hz"] - 5.5), .5, (found, without))
        self.assertGreater(found["part_expliquee"], without["part_expliquee"])
        self.assertFalse(report["cadence"]["pas_regulier"])
        self.assertIn("irrégulière", report["cadence"]["attention"])

    def test_regular_and_repeated(self):
        self.assertEqual(cadence.regular(np.round(np.arange(90) / 29.97, 3))[1], True)
        rng = np.random.default_rng(0)
        moving = [rng.integers(0, 255, (80, 80)).astype(np.uint8) for _ in range(20)]
        self.assertEqual(cadence.repeated(moving[:5] + [moving[4]] + moving[5:]), [5])
        self.assertEqual(cadence.repeated([moving[0]] * 9), [])

    def test_camera_choice(self):
        import cv2
        rng = np.random.default_rng(4)
        wide = cv2.GaussianBlur(rng.integers(0, 255, (340, 700)).astype(np.float32), (0, 0), 2)
        wide = np.clip((wide - wide.mean()) * 4 + 128, 0, 255)

        def film(shift):
            out = []
            for k in range(60):
                image = cv2.warpAffine(wide, np.float32([[1, 0, -40 - shift * k], [0, 1, -20]]), (500, 300))
                x = 250 + 20 * np.sin(k / 5)  # the subject moves, whatever the camera does
                cv2.circle(image, (int(x), 150), 30, 255, -1)
                cv2.circle(image, (int(x), 150), 5, 0, -1)
                out.append(np.clip(image + rng.normal(0, 2, image.shape), 0, 255).astype(np.uint8))
            return out

        def ask(frames, mode):
            project = engine.Project("x.mp4", [engine.Track("p", "point", {0: [250, 150]}, True)], camera=mode)
            result = engine.run(project, frames, FPS)
            return result, engines.analyse(project, result, ["camera"])["moteurs"]["camera"]["verdict"]

        still, moving = film(0), film(.5)
        result, said = ask(still, "auto")
        self.assertTrue((result["camera"] == np.eye(3)).all(), result["camera_check"])
        self.assertIn("fixe", said)
        result, said = ask(moving, "auto")
        self.assertAlmostEqual(result["camera"][-1][0, 2], -29.5, delta=1.5)
        self.assertIn("mobile", said)
        self.assertIn("bien le cas", ask(still, "fixe")[1])
        result, said = ask(moving, "fixe")
        self.assertTrue((result["camera"] == np.eye(3)).all())  # the user decides, but is told
        self.assertIn("MAIS", said)

    def test_camera_report(self):
        eye = np.repeat(np.eye(3)[None], 20, 0)
        result = dict(fps=60.0, count=20, size=[400, 300], camera=eye, camera_lost=[], tracks={})
        project = engine.Project("x.mp4")
        ask = lambda: engines.analyse(project, result, ["camera"])["moteurs"]["camera"]["verdict"]
        self.assertEqual(ask(), "caméra fixe")
        result["camera"] = eye.copy()
        result["camera"][10:, 0, 2] = 30
        self.assertIn("mobile", ask())
        result["camera_lost"] = [1, 2, 3, 4, 5]
        self.assertIn("incertain", ask())


def exported(name, subject="S01", frequency=5.5, damping=.3, height=50.0, good=True, joint="epaule_g", **more):
    """The parts of an export that the subject report reads."""
    return dict(dict(schema=export.SCHEMA, video="v.mp4", fps=120.0, frames=900, scale=dict(source="mesuree"), settings="r",
                     clip=dict(name=name, subject=subject, first=0, last=900),
                     tracks=dict(os=dict(role="reference"), mou=dict(role="point")),
                     analysis=dict(moteurs=dict(
                         ballottement=dict(mou=dict(exploitable=good, reason="trop faible", frequence_Hz=frequency,
                                                    amortissement=damping)),
                         amplitudes=dict(points=dict(mou=dict(SI=dict(creux_a_crete_mm=height)))),
                         articulations=dict(mou=dict(vertical_mm=dict(exploitable=True, par_10_deg=-2.0, articulation=joint)),
                                            note="x")))), **more)


class TakeTests(unittest.TestCase):
    def verdicts(self, *exports):
        return {line["mesure"]: line["verdict"] for line in takes.compare(exports)}

    def test_gesture(self):
        for name, move in (("face_A1", "face_A"), ("Saut 12", "Saut"), ("cuisse_relache2", "cuisse_relache"), ("Repos", "Repos"), ("3", "3")):
            self.assertEqual(takes.gesture(name), move)

    def test_agreement_and_disagreement(self):
        same = self.verdicts(exported("A1"), exported("A2", frequency=6.0, damping=.4, height=57, video="w.mp4"))
        self.assertEqual(set(same.values()), {"concordent"})
        other = self.verdicts(exported("A1"), exported("A2", frequency=6.25, damping=.45, height=60, joint="epaule_d", video="w.mp4"))
        self.assertEqual(set(other.values()), {"désaccord"})

    def test_what_is_not_a_repeat_is_never_judged(self):
        second = dict(video="w.mp4")
        self.assertEqual(self.verdicts(exported("A1"), exported("A2", good=False, **second))["frequence"], "non mesurable")
        for pair in ((exported("A1"), exported("A1")),  # the same clip twice
                     (exported("A1"), exported("B1", **second)), (exported("A1"), exported("A2", "S02", **second)),
                     (exported("A1"), exported("A2", settings="autre", **second)),
                     (exported("A1", ""), exported("A2", "", **second))):
            self.assertEqual(set(self.verdicts(*pair).values()), {"à compléter"})
        line = takes.compare([exported("A1"), exported("A2", fps=30.0, scale=dict(source="estimee"), **second)])[2]
        for words in ("cadences différentes", "moins de 60", "échelle non mesurée"):
            self.assertIn(words, line["remarque"])

    def test_page_and_table(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                takes.report(folder)
            for i, data in enumerate((exported("<b>A1"), exported("<b>A2", height=55.0, video="w.mp4"))):
                export.write_json(Path(folder) / f"{i}.json", data)
            (Path(folder) / "autre.json").write_text("[1]", encoding="utf-8")
            lines, page = takes.report(folder)
            self.assertEqual(len(lines), 4)
            self.assertNotIn("<b>", page.read_text(encoding="utf-8"))
            self.assertIn("5 (9,5 %)", page.read_text(encoding="utf-8"))
            self.assertIn("concordent", (Path(folder) / "bilan.csv").read_text(encoding="utf-8-sig"))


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

    def test_two_simulated_takes_agree(self):
        project, _ = self.project()
        project.segments = []
        out = Path(self.folder.name) / "prises"
        out.mkdir()
        clips = [engine.Clip("Saut 1", 0, 120, "S01"), engine.Clip("Saut 2", 90, 240, "S01")]
        batch.run_all([batch.Test(project, c, ["ballottement", "amplitudes"], camera="fixe") for c in clips], out)
        found = {line["mesure"]: line for line in takes.report(out)[0] if line["repere"] == "mou"}
        self.assertEqual({k: v["verdict"] for k, v in found.items()},
                         dict(frequence="concordent", amortissement="concordent", amplitude="concordent"), found)
        self.assertAlmostEqual(found["frequence"]["moyenne"], 4.5, delta=.5)

    def test_queue_compares_settings_and_survives_a_failure(self):
        project, _ = self.project()
        jump = project.clips[0]
        tests = [batch.Test(project, jump, ["ballottement", "rebond"]),
                 batch.Test(project, jump, ["ballottement"], camera="fixe"),
                 batch.Test(engine.Project("absente.avi", project.tracks)), batch.Test(project, project.clips[1], ["rebond"])]
        said, out = [], Path(self.folder.name) / "file"
        out.mkdir()
        read = []
        load = engine.load_video
        engine.load_video = lambda *a, **k: read.append(a) or load(*a, **k)
        try:
            lines, failed = batch.run_all(tests, out, lambda i, state: said.append((i, state.split(" :")[0])))
        finally:
            engine.load_video = load
        self.assertEqual((failed, len(read)), (1, 3))  # the two settings of one clip share its frames
        self.assertEqual(said[-4:], [(2, "en cours"), (2, "échec"), (3, "en cours"), (3, "terminé")])
        first, second = lines[0], lines[1]
        self.assertAlmostEqual(first["frequence_Hz"], 4.5, delta=.5)
        self.assertNotEqual(first["reglages"], second["reglages"])
        still = dict(role="point", position_px=[[0, 0]])
        weak = dict(tracks=dict(mou=still), analysis=dict(cadence=dict(images_par_s=60), moteurs=dict(
            ballottement=dict(mou=dict(exploitable=False, frequence_Hz=10.0, amortissement=1.0, reason="trop faible")))))
        self.assertNotIn("frequence_Hz", batch.rows(1, tests[0], weak)[0])
        self.assertIn("Cannot open", lines[2]["remarque"])
        import csv
        with open(out / "comparaison.csv", encoding="utf-8-sig", newline="") as stream:
            table = list(csv.DictReader(stream))
        self.assertEqual([r["test"] for r in table], ["1", "2", "3", "4"])
        self.assertEqual(project.segments, [[10, 200]])
        stopped = batch.run_all(tests[:2], Path(tempfile.mkdtemp(dir=self.folder.name)), stopped=lambda: True)[0]
        self.assertEqual([r["remarque"] for r in stopped], ["non lancé"] * 2)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 absent")
    def test_guided_menu(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QPushButton
        from motion_tracker.ui import Window
        app = QApplication.instance() or QApplication([])
        window = Window()
        self.addCleanup(window.close)
        project = engine.Project(str(self.video))
        window.load(project)
        self.addCleanup(window.capture.release)
        messages = []
        window.fail = messages.append
        window.show()
        window.resize(1150, 800)
        window.clip_subject.setText("s03")
        window.add_clip()
        window.add_clip()
        self.assertEqual([c.name for c in project.clips], ["s03", "s03 (2)"])
        window.clip_name.setText("Course rapide · été 2")
        window.add_clip()
        self.assertEqual(project.clips[-1].subject, "s03")
        self.assertFalse({"Début ici", "Fin ici"} & {b.text() for b in window.findChildren(QPushButton)})
        window.apply_fps(240)
        self.assertIn("240.00", window.measurements.text())
        window.reset_fps.click()
        self.assertEqual(project.fps, 0)
        self.assertIn("auto", window.measurements.text())
        window.panel.setCurrentIndex(1)
        pose = synthetic_pose(np.zeros((240, 2)))
        for row in pose["landmarks_world_m"]:
            row[11][1] = row[12][1] = -.4
        window.pose = pose
        window.auto_segments()
        self.assertEqual(project.segments, [[0, 240]])
        window.segment_view.setCurrentText("Dos")
        window.auto_segments()
        self.assertEqual(project.segments, [[0, 240]])
        window.set_range(20, 100)
        window.mark_start()
        window.report.setPlainText("ancien rapport")
        window.clear_segments()
        self.assertEqual(project.segments, [[0, 20], [100, 240]])
        self.assertFalse(window.report.toPlainText())
        window.set_range(0, 240)
        window.segment_list.setCurrentRow(0)
        window.remove_segment()
        self.assertEqual(project.segments, [[100, 240]])
        window.mark_start()
        window.clear_segments()
        self.assertIsNone(window.segment_start)
        self.assertEqual(project.segments, [])
        window.series.setCurrentText("Bras gauche")
        window.auto_frame = 0
        window.posed(pose, "")
        self.assertEqual(project.scale_source, "estimee")
        self.assertAlmostEqual(project.mm_per_px, 2)
        self.assertEqual([t.name for t in project.tracks], ["epaule_g", "bras_g"])
        window.tracks.setCurrentRow(1)
        window.on_click(132, 144, False)
        window.auto_place()
        self.assertEqual(project.tracks[1].seeds[0], [132, 144])
        window.track_name.setText("Ma marque 3")
        window.add_track()
        window.on_click(99, 99, False)
        self.assertEqual(project.tracks[-1].seeds[0], [99, 99])
        window.layers["pose"].click()
        app.processEvents()
        self.assertTrue(any(len(o[2]) > 2 for o in window.view.overlay))
        project.mm_per_px, project.scale_source = 3, "mesuree"
        window.posed(pose, "")
        self.assertEqual(project.mm_per_px, 3)
        window.marks.click()
        window.track()
        self.assertIn("trois références", messages.pop())
        self.assertFalse(messages)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 absent")
    def test_window_clips(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from motion_tracker.ui import Window
        app, window, said = QApplication.instance() or QApplication([]), Window(), []
        window.fail = said.append
        from motion_tracker import ui
        self.assertEqual(window.use_tapir.isEnabled(), not ui.missing("TAPIR"))
        self.assertEqual(window.sports_button.isEnabled(), not ui.missing("Sports2D"))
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
        window.layers["trail"].click()
        window.layers["delta"].click()
        self.assertTrue(any("Δx" in item[0] for item in window.view.overlay))
        self.assertTrue(any(len(item[2]) > 1 for item in window.view.overlay))
        for box in window.layers.values():
            box.setChecked(False)
        self.assertEqual(window.view.overlay, [])
        self.assertEqual(window.report_data()["moteurs"].keys(), {"ballottement", "rebond"})
        window.slider.setValue(209)
        window.advance()
        self.assertEqual(window.slider.value(), 90)
        window.whole_video()
        self.assertEqual((window.first, window.last, window.result), (0, 240, None))
        window.clips.setCurrentRow(0)
        window.open_clip()
        self.assertEqual((window.first, window.last, window.active_clip().name), (90, 210, "Saut"))
        window.queue_current()
        window.camera.setCurrentIndex(1)
        window.queue_current()  # same clip, another setting
        window.load(engine.Project(str(self.video), project.tracks[:1]))  # the queue outlives a change of video
        window.queue_current()
        self.addCleanup(window.capture.release)
        self.assertEqual([t.camera for t in window.queue], ["auto", "fixe", "auto"])  # each video has its own choice
        self.assertEqual([t.name for t in window.queue], ["Saut", "Saut", "essai"])
        window.unqueue()  # nothing chosen: nothing removed
        with tempfile.TemporaryDirectory() as folder:
            window.run_queue(folder)
            self.assertFalse(window.panel.isEnabled())
            window.worker.wait()
            app.processEvents()
            self.assertTrue((window.queue_folder / "comparaison.csv").is_file())
            self.assertTrue((window.queue_folder / "bilan.html").is_file())
            self.assertIn("Bilan :", window.info.text())
            self.assertEqual(len(list(window.queue_folder.glob("*/tracks.json"))), 3)
        self.assertTrue(window.panel.isEnabled())
        self.assertIn("[terminé]", window.queue_list.item(2).text())
        self.assertIn("Saut", window.report.toPlainText())
        window.project.tracks.clear()
        window.queue_current()
        self.assertEqual((len(window.queue), len(said)), (3, 2))  # no mark: refused at once
        window.queue_list.setCurrentRow(0)
        window.unqueue()
        self.assertEqual(len(window.queue), 2)


if __name__ == "__main__":
    unittest.main()

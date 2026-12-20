import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from audit_renderer_plugins import digest
from torso_region_weights import DETAILED_REGIONS, REGIONS, detailed_torso_weights, export, torso_weights


MARKS = dict(left_hip=[.15, 0, 0], right_hip=[-.15, 0, 0], shoulder_center=[0, .6, 0],
             sternum=[0, .45, .16], chest_boundary=[0, .35, 0], pelvis_boundary=[0, .14, 0])
POINTS = np.array([[0, .5, -.11], [.1, .5, .15], [-.1, .5, .15],
                   [0, .25, 0], [0, .08, 0], [.15, .08, 0], [-.15, .08, 0],
                   [0, .35, .15], [2, 0, 0]])
MASK = np.arange(len(POINTS)) < 8


class TorsoRegionWeightsTests(unittest.TestCase):
    def test_partition_and_outside(self):
        w = torso_weights(POINTS, MASK, MARKS, .04)
        np.testing.assert_array_equal(w[:7], np.eye(len(REGIONS)))
        np.testing.assert_allclose(w[7], [0, .25, .25, .5, 0, 0, 0])
        np.testing.assert_array_equal(w[~MASK], 0)
        np.testing.assert_allclose(w[MASK].sum(axis=1), 1)

    def test_pose_frame_rotation_and_translation(self):
        rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
        shift = np.array([3, -2, 1])
        moved = {k: rotation @ v + shift for k, v in MARKS.items()}
        np.testing.assert_allclose(torso_weights(POINTS @ rotation.T + shift, MASK, moved, .04),
                                   torso_weights(POINTS, MASK, MARKS, .04), atol=1e-12)
        with self.assertRaisesRegex(ValueError, "overlap"):
            torso_weights(POINTS, MASK, MARKS, .3)

    def test_export_binds_landmarks_to_input_without_editing_it(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            proxy = path / "physics_proxy.npz"
            faces = np.array([[0, 1, 2]])
            np.savez(proxy, body_surface=POINTS, body_faces=faces, body_region=MASK.astype(int))
            proxy.with_suffix(".json").write_text(json.dumps(dict(
                schema="sphysics.physics_proxy.v1", region_names=["unknown", "torso"],
                body_vertex_count=len(POINTS), body_face_count=len(faces))))
            marks = path / "landmarks.json"
            sha = digest(proxy)
            marks.write_text(json.dumps(dict(schema="gs.torso_landmarks.v1", proxy_sha256=sha,
                marks_m=MARKS, blend_width_m=.04, young_kpa=dict.fromkeys(REGIONS, 20.))))
            result = export(proxy, marks, path / "out")
            self.assertEqual(result["proxy_sha256"], sha)
            self.assertEqual(digest(proxy), sha)
            self.assertFalse(result["metric_validated"])
            with np.load(path / "out/torso_weights.npz", allow_pickle=False) as data:
                np.testing.assert_allclose(data["young_kpa"][MASK], 20)
                self.assertTrue(np.isnan(data["young_kpa"][~MASK]).all())
            with self.assertRaises(FileExistsError):
                export(proxy, marks, path / "out")
            with proxy.open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaisesRegex(ValueError, "different proxy"):
                export(proxy, marks, path / "mismatch")

    def test_detailed_envelopes_keep_anterior_posterior_and_distal_limits(self):
        names = ["unknown", "torso", "left_upper_leg", "right_upper_leg"]
        points = np.array([[.12, .48, .15], [-.12, .48, .15], [.12, .48, -.15], [0, .48, .15],
                           [.12, .08, -.14], [-.12, .08, -.14], [.12, .02, -.14],
                           [.12, .08, .14], [.12, -.3, -.14], [.12, .08, -.14], [.19, .48, .15]])
        labels = np.array([1, 1, 1, 1, 1, 1, 2, 1, 2, 0, 1])
        envelopes = {
            "left_breast": dict(center_m=points[0].tolist(), radii_m=[.1, .1, .1], core_fraction=.4),
            "right_breast": dict(center_m=points[1].tolist(), radii_m=[.08, .09, .1], core_fraction=.4),
            "left_glute": dict(center_m=points[4].tolist(), radii_m=[.1, .12, .1], core_fraction=.4),
            "right_glute": dict(center_m=points[5].tolist(), radii_m=[.1, .12, .1], core_fraction=.4),
        }
        weights = detailed_torso_weights(points, labels, names, MARKS, .04, envelopes)
        i = {name: DETAILED_REGIONS.index(name) for name in envelopes}
        self.assertEqual(weights[0, i["left_breast"]], 1)
        self.assertEqual(weights[1, i["right_breast"]], 1)
        self.assertEqual(weights[4, i["left_glute"]], 1)
        self.assertEqual(weights[5, i["right_glute"]], 1)
        np.testing.assert_array_equal(weights[[2, 3, 7, 8, 9]][:, list(i.values())], 0)
        self.assertGreater(weights[6, i["left_glute"]], 0)
        self.assertLess(weights[6, i["left_glute"]], 1)
        self.assertGreater(weights[10, i["left_breast"]], 0)
        self.assertLess(weights[10, i["left_breast"]], 1)
        np.testing.assert_allclose(weights.sum(axis=1), labels != 0)

        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            proxy = path / "physics_proxy.npz"
            np.savez(proxy, body_surface=points, body_faces=np.array([[0, 1, 2]]), body_region=labels,
                     body_core=points + [0, 0, .03], body_core_anchor=points + [0, 0, .07])
            proxy.with_suffix(".json").write_text(json.dumps(dict(schema="sphysics.physics_proxy.v1",
                region_names=names, body_vertex_count=len(points), body_face_count=1)))
            marks = path / "landmarks.json"
            density = dict.fromkeys(DETAILED_REGIONS, 1000.)
            density["left_glute"] = 1100.
            settings = dict(schema="gs.torso_landmarks.v2", proxy_sha256=digest(proxy), marks_m=MARKS,
                            blend_width_m=.04, envelopes=envelopes, young_kpa=dict.fromkeys(DETAILED_REGIONS, 20.),
                            density_kg_m3=density, damping_pa_s=dict.fromkeys(DETAILED_REGIONS, 0.))
            marks.write_text(json.dumps(settings))
            report = export(proxy, marks, path / "out")
            self.assertEqual(report["schema"], "gs.torso_weights.v2")
            self.assertEqual(report["localized_vertices"]["left_glute"], 2)
            self.assertEqual(report["support_distance_source"]["rig_anchor_distance_m"], "body_core_anchor")
            with np.load(path / "out/torso_weights.npz", allow_pickle=False) as data:
                np.testing.assert_array_equal(data["torso_mask"], labels == 1)
                np.testing.assert_array_equal(data["material_mask"], labels != 0)
                np.testing.assert_allclose(data["weights"], weights)
                np.testing.assert_allclose(data["density_kg_m3"][labels != 0],
                                           1000 + 100 * weights[labels != 0, i["left_glute"]])
                np.testing.assert_array_equal(data["damping_pa_s"][labels != 0], 0)
                np.testing.assert_allclose(data["core_depth_m"][labels != 0], .03)
                np.testing.assert_allclose(data["rig_anchor_distance_m"][labels != 0], .07)
                self.assertTrue(np.isnan(data["core_depth_m"][labels == 0]).all())
            envelopes["left_glute"]["radii_m"] = [.13, .12, .1]
            with self.assertRaisesRegex(ValueError, "left_glute envelope crosses"):
                detailed_torso_weights(points, labels, names, MARKS, .04, envelopes)


if __name__ == "__main__":
    unittest.main()

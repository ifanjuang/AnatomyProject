import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from audit_renderer_plugins import digest
from torso_region_weights import REGIONS, export, torso_weights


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


if __name__ == "__main__":
    unittest.main()

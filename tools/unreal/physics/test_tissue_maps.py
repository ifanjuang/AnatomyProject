"""Synthetic fixtures only: two cylindrical legs and an arm beside the torso."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from audit_renderer_plugins import digest
from tissue_maps import export, neighbour_regions, tissue_maps


NAMES = ["unknown", "torso", "left_upper_leg", "left_lower_leg", "right_upper_leg",
         "left_upper_arm"]
# pelvis, left hip, helper (non structural), left knee, left ankle, right hip, right knee,
# chest, shoulder, elbow
JOINTS = np.array([[0, 1.0, 0], [.1, .95, 0], [.1, .72, 0], [.1, .5, 0], [.1, .05, 0],
                   [-.1, .95, 0], [-.1, .5, 0], [0, 1.4, 0], [.22, 1.4, 0], [.22, 1.1, 0]])
PARENTS = np.array([-1, 0, 1, 2, 3, 0, 5, 0, 7, 8])
STRUCTURAL = np.array([1, 1, 0, 1, 1, 1, 1, 1, 1, 1])
JOINT_REGIONS = np.array([1, 2, 2, 3, 3, 4, 4, 1, 5, 5])


def proxy(points, regions, rotation=np.eye(3), shift=np.zeros(3)):
    return dict(body_surface=np.asarray(points) @ rotation.T + shift,
                body_region=np.asarray(regions), joint_positions=JOINTS @ rotation.T + shift,
                joint_parent=PARENTS, joint_structural_mask=STRUCTURAL, joint_region=JOINT_REGIONS)


# Thigh surface at 80 mm, shin front at 25 mm, a right thigh point, a torso point
# closer to the humerus than to any torso segment, and an arm point closer to the spine.
POINTS = [[.18, .7, 0], [.1, .3, .025], [-.1, .7, .08], [.17, 1.25, 0], [.05, 1.25, 0]]
REGIONS = [2, 3, 4, 1, 5]


class TissueMapsTests(unittest.TestCase):
    def test_bone_distance_stays_on_the_vertex_limb(self):
        arrays, report = tissue_maps(proxy(POINTS, REGIONS), NAMES)
        np.testing.assert_allclose(arrays["bone_distance_m"], [.08, .025, .08, .15, .17])
        self.assertEqual(report["all_bone_fallback_regions"], [])
        self.assertEqual(neighbour_regions("left_lower_leg", NAMES), ["left_upper_leg", "left_lower_leg"])
        self.assertEqual(neighbour_regions("torso", NAMES), ["torso"])

    def test_layers_are_absolute_and_sum_to_depth(self):
        arrays, report = tissue_maps(proxy(POINTS, REGIONS), NAMES)
        total = arrays["skin_m"] + arrays["fat_m"] + arrays["muscle_m"]
        np.testing.assert_allclose(total, arrays["soft_depth_m"])
        self.assertAlmostEqual(arrays["soft_depth_m"][0], .064)
        self.assertAlmostEqual(arrays["skin_m"][0], .002)
        self.assertAlmostEqual(arrays["fat_m"][0], .012)
        # Shin: 10 mm of soft depth cannot hold the whole fat prior plus muscle.
        self.assertAlmostEqual(arrays["soft_depth_m"][1], .010)
        self.assertAlmostEqual(arrays["muscle_m"][1], .010 - .0018 - .006)
        self.assertEqual(report["depth_capped_vertices"], 2)
        self.assertLess(arrays["mobility"][1], arrays["mobility"][0])

    def test_external_fat_is_used_and_clipping_is_reported(self):
        arrays, report = tissue_maps(proxy(POINTS, REGIONS), NAMES, fat_m=np.full(5, .02))
        self.assertAlmostEqual(arrays["fat_m"][0], .02)
        self.assertAlmostEqual(arrays["muscle_m"][1], 0)
        self.assertEqual(report["fat_clipped_vertices"], 1)
        with self.assertRaisesRegex(ValueError, "per vertex"):
            tissue_maps(proxy(POINTS, REGIONS), NAMES, fat_m=np.zeros(3))

    def test_features_are_limited_to_their_regions(self):
        features = [dict(name="shin", kind="bony", regions=["left_lower_leg"],
                         points_m=[[.1, .45, .025], [.1, .1, .025]], inner_m=.01, outer_m=.03),
                    dict(name="gluteal_fold", kind="retaining", regions=["left_upper_leg"],
                         points_m=[[.18, .7, 0]], inner_m=.01, outer_m=.5, strength=.5)]
        arrays, report = tissue_maps(proxy(POINTS, REGIONS), NAMES, features=features)
        np.testing.assert_allclose(arrays["bony_weight"], [0, 1, 0, 0, 0])
        np.testing.assert_allclose(arrays["retaining_weight"], [.5, 0, 0, 0, 0])
        self.assertEqual(arrays["mobility"][1], 0)
        self.assertEqual(report["feature_support"], {"shin": 1, "gluteal_fold": 1})
        with self.assertRaisesRegex(ValueError, "region names"):
            tissue_maps(proxy(POINTS, REGIONS), NAMES, features=[dict(features[0], regions=["shin"])])

    def test_rigid_motion_does_not_change_the_maps(self):
        rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
        first, _ = tissue_maps(proxy(POINTS, REGIONS), NAMES)
        moved, _ = tissue_maps(proxy(POINTS, REGIONS, rotation, np.array([3, -2, 1])), NAMES)
        for key in first:
            np.testing.assert_allclose(moved[key], first[key], atol=1e-12, err_msg=key)

    def test_export_binds_settings_to_the_proxy(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            npz = path / "physics_proxy.npz"
            arrays = proxy(POINTS, REGIONS)
            np.savez(npz, body_faces=np.array([[0, 1, 2]]), **arrays)
            npz.with_suffix(".json").write_text(json.dumps(dict(
                schema="sphysics.physics_proxy.v1", region_names=NAMES, body_vertex_count=len(POINTS))))
            sha = digest(npz)
            settings = path / "features.json"
            settings.write_text(json.dumps(dict(schema="gs.tissue_features.v1", proxy_sha256=sha,
                                                priors={"upper_leg": {"skin_m": .003}})))
            report = export(npz, path / "out", settings)
            self.assertEqual(digest(npz), sha)
            self.assertFalse(report["metric_validated"])
            with np.load(path / "out/tissue_maps.npz", allow_pickle=False) as data:
                self.assertAlmostEqual(float(data["skin_m"][0]), .003)
            self.assertTrue((path / "out/mobility_preview.ply").is_file())
            with self.assertRaises(FileExistsError):
                export(npz, path / "out", settings)
            fat = path / "fat.npz"
            np.savez(fat, fat_m=np.zeros(len(POINTS)), proxy_sha256="other")
            with self.assertRaisesRegex(ValueError, "different proxy"):
                export(npz, path / "fat_out", fat=fat)
            with npz.open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaisesRegex(ValueError, "different proxy"):
                export(npz, path / "mismatch", settings)


if __name__ == "__main__":
    unittest.main()

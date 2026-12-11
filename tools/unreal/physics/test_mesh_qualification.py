import json
import unittest

import numpy as np

from mesh_qualification import qualify_rest, qualify_deformation


class MeshQualificationTests(unittest.TestCase):
    def setUp(self):
        self.x = np.array([[0., 0, 0], [1., 0, 0], [0., 1, 0], [0., 0, 1]]) * .02
        self.t = np.array([[0, 1, 2, 3]])
        self.r = np.array([4])

    def test_equilateral_mean_ratio_and_metric_scale(self):
        x = np.array([[0., 0, 0], [1., 0, 0], [.5, np.sqrt(3)/2, 0],
                      [.5, np.sqrt(3)/6, np.sqrt(2/3)]])
        a = qualify_rest(x, self.t)
        b = qualify_rest(x * .001, self.t)
        self.assertTrue(a["accepted"])
        self.assertTrue(b["accepted"])
        self.assertAlmostEqual(a["min_mean_ratio"], 1.)
        self.assertAlmostEqual(b["min_mean_ratio"], 1.)
        self.assertAlmostEqual(b["total_absolute_volume_m3"] /
                               a["total_absolute_volume_m3"], 1e-9, places=14)

    def test_orientation_degeneracy_and_duplicates(self):
        for t, key in [(self.t[:, [0, 2, 1, 3]], "inverted_tets"),
                       (np.array([[0, 1, 2, 2]]), "repeated_vertex_tets"),
                       (np.repeat(self.t, 2, axis=0), "duplicate_tets")]:
            with self.subTest(key=key):
                q = qualify_rest(self.x, t)
                self.assertFalse(q["accepted"])
                self.assertGreater(q[key], 0)
                json.dumps(q, allow_nan=False)
        x = self.x.copy()
        x[3] = [.002, .002, 0]
        self.assertEqual(qualify_rest(x, self.t)["zero_volume_tets"], 1)

    def test_shared_face_and_overlapping_neighbor(self):
        x = np.vstack([self.x, [0, 0, -.02]])
        t = np.array([[0, 1, 2, 3], [0, 2, 1, 4]])
        q = qualify_rest(x, t)
        self.assertTrue(q["accepted"])
        self.assertEqual(q["interior_faces"], 1)
        self.assertEqual(q["boundary_faces"], 6)
        x[4, 2] *= -1
        t[1] = [0, 1, 2, 4]
        q = qualify_rest(x, t)
        self.assertFalse(q["accepted"])
        self.assertEqual(q["orientation_conflicts"], 1)

    def test_nonmanifold_face(self):
        x = np.vstack([self.x, [0, 0, -.02], [.001, .001, .03]])
        t = np.array([[0, 1, 2, 3], [0, 2, 1, 4], [0, 1, 2, 5]])
        q = qualify_rest(x, t)
        self.assertFalse(q["accepted"])
        self.assertEqual(q["nonmanifold_faces"], 1)

    def test_rigid_pose_preserves_jacobian_and_stretches(self):
        R = np.array([[0., -1, 0], [1., 0, 0], [0., 0, 1]])
        y = self.x @ R.T + [.3, -.2, .4]
        a = qualify_deformation(self.x, y, self.t, self.r)
        self.assertTrue(a["accepted"])
        for key in ["min_j", "max_j", "signed_volume_ratio",
                    "min_principal_stretch", "max_principal_stretch"]:
            self.assertAlmostEqual(a["summary"][key], 1.)
        self.assertAlmostEqual(a["regions"]["4"]["mean_absolute_local_volume_error"], 0.)

    def test_compression_shear_and_inversion(self):
        for F in [np.diag([.5, 1, 1]), np.array([[1., .4, 0], [0, 1, .2], [0, 0, 1]])]:
            y = self.x @ F.T
            a = qualify_deformation(self.x, y, self.t, self.r)
            self.assertAlmostEqual(a["summary"]["min_j"], np.linalg.det(F))
            s = np.linalg.svd(F, compute_uv=False)
            self.assertAlmostEqual(a["summary"]["max_principal_stretch"], s.max())
            self.assertAlmostEqual(a["summary"]["min_principal_stretch"], s.min())
        a = qualify_deformation(self.x, self.x * [-1, 1, 1], self.t, self.r)
        self.assertFalse(a["accepted"])
        self.assertEqual(a["summary"]["inverted_tets"], 1)

    def test_regional_volume_error_cannot_cancel(self):
        x = np.vstack([self.x, self.x + [1., 0, 0]])
        t = np.vstack([self.t, self.t+4])
        y = x.copy()
        y[1, 0] *= .5
        y[5, 0] = 1.03
        a = qualify_deformation(x, y, t, [3, 5])
        self.assertAlmostEqual(a["summary"]["signed_volume_ratio"], 1.)
        self.assertAlmostEqual(a["summary"]["mean_absolute_local_volume_error"], .5)
        self.assertAlmostEqual(a["regions"]["3"]["min_j"], .5)
        self.assertAlmostEqual(a["regions"]["5"]["min_j"], 1.5)

    def test_invalid_input_rejected_without_mutation(self):
        before = self.x.copy()
        with self.assertRaises(ValueError):
            qualify_rest(self.x, self.t.astype(float))
        with self.assertRaises(ValueError):
            qualify_deformation(self.x, self.x, self.t, [-1])
        with self.assertRaises(ValueError):
            qualify_deformation(self.x, self.x[:-1], self.t, self.r)
        q = qualify_rest(np.vstack([self.x, [1., 1, 1]]), self.t)
        self.assertFalse(q["accepted"])
        self.assertEqual(q["unused_nodes"], 1)
        np.testing.assert_array_equal(self.x, before)

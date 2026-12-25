import importlib.util
import unittest

import numpy as np

from blind_recovery import (BOUNDS, SHAPES, base_motion, draw_truth, marker_coords, marker_weights,
                            mesh, pattern_search, simulate)
from mesh_qualification import qualify_rest


class BlindRecoveryTests(unittest.TestCase):
    def test_meshes_are_valid_pinned_volumes(self):
        for name, (_, cells, fine, _) in SHAPES.items():
            for resolution in (cells, fine):
                points, tets, pinned, grid = mesh(name, resolution)
                self.assertTrue(qualify_rest(points, tets)["accepted"], name)
                self.assertTrue(pinned.any() and not pinned.all(), name)
                self.assertFalse(pinned[grid[:, :, -1]].any(), name)

    def test_markers_match_between_fit_and_truth_meshes(self):
        for name, (_, cells, fine, _) in SHAPES.items():
            positions = []
            for resolution in (cells, fine):
                points, _, _, grid = mesh(name, resolution)
                nodes, weights = marker_weights(grid, marker_coords())
                np.testing.assert_allclose(weights.sum(axis=1), 1)
                positions.append((points[nodes] * weights[:, :, None]).sum(axis=1))
            # Same parametric markers; flat facets differ by a few millimetres at most.
            self.assertLess(np.linalg.norm(positions[0] - positions[1], axis=1).max(), .004, name)

    def test_heldout_motion_differs_from_calibration(self):
        times = np.linspace(0, .9, 91)
        first, second = base_motion("calibration", times), base_motion("heldout", times)
        np.testing.assert_array_equal(first[0], 0)
        np.testing.assert_allclose(first[-1], [0, 0, .010])
        np.testing.assert_allclose(second[-1], [0, -.015, 0])

    def test_search_recovers_a_known_optimum(self):
        target = dict(young_pa=17000.0, damping_pa_s=60.0)

        def cost(params):
            return sum(np.log2(params[k] / target[k]) ** 2 for k in target)

        found, _, _ = pattern_search(cost, BOUNDS)
        for key in target:
            self.assertLess(abs(np.log2(found[key] / target[key])), .07)

    def test_truth_is_reproducible_and_inside_bounds(self):
        self.assertEqual(draw_truth(3), draw_truth(3))
        for values in draw_truth(3).values():
            for key, (low, high) in BOUNDS.items():
                self.assertTrue(low < values[key] < high)

    @unittest.skipUnless(importlib.util.find_spec("newton"), "Newton not installed")
    def test_newton_rollout_is_finite_and_moves(self):
        markers = simulate("shoulder", SHAPES["shoulder"][1], dict(young_pa=10000, damping_pa_s=40),
                           "calibration", duration=.4)
        self.assertEqual(markers.shape[1:], (25, 3))
        self.assertTrue(np.isfinite(markers).all())
        self.assertGreater(np.linalg.norm(markers[-1] - markers[0], axis=1).max(), .001)


if __name__ == "__main__":
    unittest.main()

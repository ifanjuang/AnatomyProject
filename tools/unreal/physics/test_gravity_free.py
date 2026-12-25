import unittest

import numpy as np

from blind_recovery import SHAPES, mesh, rmse_mm
from gravity_free import STANDING, Body, settle, smooth_error, unload


class GravityFreeTests(unittest.TestCase):
    def setUp(self):
        self.rest, self.tets, self.pinned, _ = mesh("chest", (4, 4, 2))

    def test_derivatives_match_finite_differences(self):
        body = Body(self.rest, self.tets, self.pinned, 10000, STANDING)
        rng = np.random.default_rng(0)
        x = self.rest + rng.normal(0, 2e-4, self.rest.shape)
        direction = rng.normal(0, 1, x.shape)
        gradient, hessian = body.derivatives(x)
        h = 1e-7
        slope = (body.energy(x + h * direction) - body.energy(x - h * direction)) / (2 * h)
        self.assertAlmostEqual(slope / (gradient @ direction.ravel()), 1, places=5)
        change = (body.derivatives(x + h * direction)[0] - body.derivatives(x - h * direction)[0]) / (2 * h)
        np.testing.assert_allclose(hessian @ direction.ravel(), change, rtol=1e-4, atol=1e-6)

    def test_no_gravity_keeps_rest(self):
        x = settle(self.rest, self.tets, self.pinned, 10000, (0, 0, 0))
        np.testing.assert_allclose(x, self.rest, atol=1e-10)

    def test_unloading_recovers_the_rest_shape(self):
        loaded = settle(self.rest, self.tets, self.pinned, 10000, STANDING)
        self.assertGreater(rmse_mm(loaded, self.rest), 1.0)
        found, history = unload(loaded, self.tets, self.pinned, 10000)
        self.assertLess(history[-1], .01)
        self.assertLess(rmse_mm(found, self.rest), .05)

    def test_scan_error_has_requested_rms(self):
        error = smooth_error(self.rest, 1.0, np.random.default_rng(0))
        self.assertAlmostEqual(rmse_mm(error, 0), 1.0, places=6)


if __name__ == "__main__":
    unittest.main()

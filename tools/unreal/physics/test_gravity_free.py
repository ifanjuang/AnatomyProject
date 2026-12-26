import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from blind_recovery import SHAPES, mesh, rmse_mm
import gravity_free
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

    def test_holdout_cannot_change_selection(self):
        def changed_scan(*args, **kwargs):
            result = settle(*args, **kwargs)
            if args[4][0] > 0 and args[3] == 11000:
                result += .05
            return result

        with TemporaryDirectory() as tmp, patch.object(gravity_free, "mesh", return_value=mesh("chest", (4, 4, 2))):
            options = dict(young=11000, candidates_pa=[10000, 12500], margin_mm=10)
            a = gravity_free.run(Path(tmp) / "baseline", **options)
            with patch.object(gravity_free, "settle", side_effect=changed_scan):
                b = gravity_free.run(Path(tmp) / "changed", **options)
        self.assertEqual(a["holdout"]["selection"], "ambiguous")
        self.assertEqual(a["holdout"]["compatible_pa"], [10000, 12500])
        self.assertEqual(a["holdout"]["compatible_pa"], b["holdout"]["compatible_pa"])
        self.assertEqual(a["chosen_young_pa"], b["chosen_young_pa"])
        self.assertNotEqual(a["holdout"]["predictions"], b["holdout"]["predictions"])

    def test_invalid_grid_and_margin(self):
        with TemporaryDirectory() as tmp:
            for opts in (dict(margin_mm=-1), dict(candidates_pa=[1, 1]), dict(candidates_pa=[np.nan])):
                with self.assertRaises(ValueError):
                    gravity_free.run(Path(tmp) / "invalid", **opts)

    def test_scan_error_has_requested_rms(self):
        error = smooth_error(self.rest, 1.0, np.random.default_rng(0))
        self.assertAlmostEqual(rmse_mm(error, 0), 1.0, places=6)


if __name__ == "__main__":
    unittest.main()

from pathlib import Path
import tempfile
import unittest

import numpy as np

from measure_thoracic_press import measure
from mesh_qualification import qualify_rest
from newton_xr_press import load_sphere_trajectory
from thoracic_press_fixture import export_fixture, make_case, ue_cm


class ThoracicPressTests(unittest.TestCase):
    def test_curved_mesh_and_wall(self):
        for cells in (4, 6, 8, 10):
            with self.subTest(cells=cells):
                case, tip = make_case(cells)
                rest = case["rest"]
                self.assertTrue(qualify_rest(rest, case["tets"])["accepted"])
                self.assertEqual(int(case["pinned"].sum()), (cells + 1)**2)
                np.testing.assert_array_equal(rest[case["pinned"], 0], 0.)
                np.testing.assert_allclose(ue_cm(rest[tip]), [5.5, 0, 0])
        np.testing.assert_allclose(ue_cm(np.array([1., 2., 3.])), [100, -300, 200])

    def test_shared_trajectory_and_marker_measurement(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "shared"
            info = export_fixture(path, 4)
            slow = load_sphere_trajectory(path / "sonde-lent-si.csv", 1/300)
            fast = load_sphere_trajectory(path / "sonde-rapide-si.csv", 1/300)
            start = info["release_start"]
            np.testing.assert_array_equal([p.a for p in fast[:start+1]], [p.a for p in slow[:start+1]])
            self.assertEqual(fast[0].radius, info["probe_radius_m"])
            np.testing.assert_allclose(fast[info["release_end"]["rapide"]].a, fast[0].a)
            self.assertLess(slow[info["release_end"]["rapide"]].a[0], slow[0].a[0])
            with self.assertRaisesRegex(ValueError, "consecutive"):
                load_sphere_trajectory(path / "sonde-rapide-si.csv", 1/60)

            trace = np.column_stack((np.arange(len(fast))/300, np.zeros((len(fast), 4))))
            trace[start-4:start+1, 1] = -.3
            end = info["release_end"]["rapide"]
            trace[end+2, 1] = .05
            metric = measure(trace, info, "rapide")
            self.assertEqual(metric["peak_compression_mm"], 3.)
            self.assertEqual(metric["peak_rebound_after_retreat_mm"], .5)
            self.assertEqual(metric["return_after_retreat_ms"], 10.)
            with self.assertRaisesRegex(ValueError, "one finite sample"):
                measure(trace[:-1], info, "rapide")

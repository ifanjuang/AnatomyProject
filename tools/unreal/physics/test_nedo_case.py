import tempfile
import unittest
from pathlib import Path
import numpy as np
from nedo_case import compression_case, validate_case, load_case, material_parameters
from mesh_qualification import qualify_rest


class NeDOCaseTests(unittest.TestCase):
    def setUp(self):
        self.case = compression_case(steps=5, cells=2)

    def test_fixture(self):
        c = self.case
        self.assertEqual(len(c["tets"]), 48)
        self.assertTrue(qualify_rest(c["rest"], c["tets"])["accepted"])
        self.assertEqual(set(c["regions"]), {0, 1})
        top = c["rest"][c["pinned"], 1] > .03
        np.testing.assert_allclose(c["pin_targets"][-1, top, 1], .048)
        np.testing.assert_array_equal(c["pin_targets"][0], c["initial"][c["pinned"]])
        self.assertTrue((~c["pinned"]).any())

    def test_material_roundtrip(self):
        base, scale = material_parameters(self.case)
        np.testing.assert_allclose(base*scale, self.case["young"], rtol=1e-14)
        self.assertEqual(len(np.unique(scale)), 2)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"case.npz"
            np.savez(p, **self.case)
            q = load_case(p)
            for k in ("rest", "tets", "regions", "pin_targets", "density"):
                np.testing.assert_array_equal(q[k], self.case[k])

    def test_reject_unsupported_data(self):
        c = self.case
        for changes in (dict(frame="camera"), dict(poisson=[.3, .4]),
                        dict(poisson=.5), dict(density=np.zeros(len(c["tets"]))),
                        dict(anisotropy=True), dict(dt=0),
                        dict(pinned=np.ones(len(c["rest"]), bool)),
                        dict(pin_targets=c["pin_targets"]+.01)):
            with self.subTest(changes=list(changes)):
                with self.assertRaises(ValueError):
                    validate_case(dict(c, **changes))

    def test_initial_inversion_rejected(self):
        c = self.case
        y = c["initial"] * [-1, 1, 1]
        targets = c["pin_targets"].copy()
        targets[0] = y[c["pinned"]]
        with self.assertRaises(ValueError):
            validate_case(dict(c, initial=y, pin_targets=targets))

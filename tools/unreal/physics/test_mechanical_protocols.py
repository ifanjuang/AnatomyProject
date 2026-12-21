import unittest
import numpy as np
from lateral_bulge_benchmark import release_case
from mechanical_protocols import make_case
from newton_case_runner import mechanical_parameters, regional_damping
from xpbd_case_runner import simulate


class MechanicalProtocolTests(unittest.TestCase):
    def test_protocol_geometry_and_pin_targets(self):
        for name in ("compression","shear","flexion","release"):
            with self.subTest(name=name):
                c=make_case(name,steps=5,cells=2,amplitude=.1)
                pins=c["rest"][c["pinned"]]
                top=pins[:,1]>.03
                y=c["pin_targets"]
                np.testing.assert_array_equal(y[0],pins)
                np.testing.assert_allclose(y[:,~top],np.broadcast_to(pins[~top],y[:,~top].shape))
                if name=="release":
                    np.testing.assert_array_equal(y[-1],pins)
                    self.assertAlmostEqual(y[:,top,1].min(),.054)
                elif name=="compression":
                    self.assertAlmostEqual(y[-1,top,1].mean(),.054)
                elif name=="shear":
                    np.testing.assert_allclose(y[-1,top,0]-pins[top,0],.006)
                else:
                    a=pins[top]
                    b=y[-1,top]
                    np.testing.assert_allclose(np.linalg.norm(a[:,None]-a,axis=-1),
                                               np.linalg.norm(b[:,None]-b,axis=-1),atol=1e-12)
                    self.assertGreater(np.linalg.norm(b-a),0.)

    def test_invalid_protocols(self):
        for args in (("bad",),("shear",1),("release",5,2,.8)):
            with self.assertRaises(ValueError):
                make_case(*args)

    def test_free_rebound_preserves_state_and_keeps_only_the_base_pinned(self):
        case = make_case("compression", steps=5, cells=2, amplitude=.10)
        rest = case["rest"]
        previous, initial = rest.copy(), rest.copy()
        previous[:, 1] *= .92
        initial[:, 1] *= .90
        release = release_case(case, [previous, initial], steps=7)

        expected_base = rest[:, 1] == 0.
        np.testing.assert_array_equal(release["pinned"], expected_base)
        np.testing.assert_array_equal(release["initial"], initial)
        np.testing.assert_allclose(release["velocity"], (initial - previous) / case["dt"])
        np.testing.assert_array_equal(release["pin_targets"], np.repeat(initial[expected_base][None], 8, axis=0))
        np.testing.assert_array_equal(release["tets"], case["tets"])

    def test_newton_material_parameters(self):
        c=make_case("compression",steps=4,cells=2)
        m,mu,lam,v=mechanical_parameters(c)
        self.assertAlmostEqual(m.sum(),np.dot(c["density"],v))
        np.testing.assert_allclose(mu*(3*lam+2*mu)/(lam+mu),c["young"])
        np.testing.assert_allclose(lam/(2*(lam+mu)),c["poisson"])
        self.assertTrue((m>0).all())

    def test_newton_damping_is_keyed_by_region(self):
        regions = np.array([4, 7, 4, 9])
        np.testing.assert_array_equal(regional_damping(regions, {4: 5., 7: 20.}),
                                      [5., 20., 5., 0.])
        for coefficients in ({8: 1.}, {4: -1.}, {4: np.inf}):
            with self.subTest(coefficients=coefficients), self.assertRaises(ValueError):
                regional_damping(regions, coefficients)

    def test_xpbd_small_amplitude_protocols(self):
        for name in ("compression","shear","flexion","release"):
            with self.subTest(name=name):
                c=make_case(name,steps=6,cells=2,amplitude=.02)
                y,r=simulate(c,iterations=12)
                self.assertTrue(r["accepted"],r)
                np.testing.assert_allclose(y[:,c["pinned"]],c["pin_targets"],atol=1e-12)

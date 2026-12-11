import unittest
import numpy as np
from xr_press_case import press_case, RADIUS, SIZE
from xr_hand_proxy import signed_distance
from xr_press_fixture import run_press


class SharedPressCaseTests(unittest.TestCase):
    def test_shared_geometry_and_motion(self):
        a,b=press_case(120,4,"sphere"),press_case(120,4,"capsule")
        np.testing.assert_array_equal(a["rest"],b["rest"])
        np.testing.assert_array_equal(a["indices"],b["indices"])
        np.testing.assert_array_equal(a["free"],b["free"])
        self.assertAlmostEqual(a["mass"].sum(),1000*SIZE**3)
        self.assertAlmostEqual(a["bulk"],a["lame"]+2*a["mu"]/3)
        for pa,pb in zip(a["probes"],b["probes"]):
            np.testing.assert_allclose(pa.a,(pb.a+pb.b)/2)
            self.assertAlmostEqual(np.linalg.norm(pb.b-pb.a),.016)
            self.assertEqual(pb.radius,RADIUS)
        p=np.array([[SIZE/2,SIZE,SIZE/2]])
        self.assertAlmostEqual(signed_distance(p,a["probes"][0])[0],.003)
        self.assertAlmostEqual(signed_distance(p,a["probes"][60])[0],-.006)
        self.assertAlmostEqual(signed_distance(p,b["probes"][-1])[0],.003)

    def test_invalid_probe(self):
        with self.assertRaises(ValueError):
            press_case(probe="unknown")

    def test_xpbd_capsule_reference(self):
        frames,t,r=run_press(steps=120,cells=2,iterations=12,probe="capsule")
        self.assertTrue(r["completed"],r["failure"])
        self.assertTrue(r["contact_observed"])
        self.assertEqual(len(frames),121)
        self.assertFalse(r["qualified_for_runtime"])

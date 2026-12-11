import unittest
import numpy as np
from xr_hand_proxy import Capsule
from xr_hand_contact import transform_capsules, interpolate, contact_forces, boundary_areas
from xr_press_fixture import run_press
from volume_fixture import build
from tissue_field import Tissue


def sphere(k,p,r=.01):
    p=np.asarray(p,dtype=float)
    return Capsule(k,p,p,r)


class XRHandContactTests(unittest.TestCase):
    def test_explicit_transform(self):
        c=sphere(33,[100,200,300],1.)
        q=transform_capsules([c],np.diag([-1,1,1]),[1,0,0],.01)[0]
        np.testing.assert_allclose(q.a,[0,2,3])
        self.assertAlmostEqual(q.radius,.01)
        with self.assertRaises(ValueError):
            transform_capsules([c],np.diag([2,1,1]),[0,0,0],.01)

    def test_interpolation_loss_and_epoch(self):
        p=[sphere(33,[0,0,0]),sphere(133,[0,0,0])]
        q=[sphere(33,[.006,0,0]),sphere(34,[0,0,0])]
        frames,dropped=interpolate(p,q,.01)
        self.assertEqual(len(frames),3)
        self.assertEqual(dropped,(34,133))
        np.testing.assert_allclose(frames[0][0].a,[.002,0,0])
        np.testing.assert_allclose(frames[-1][0].a,[.006,0,0])
        frames,dropped=interpolate(p,q,.01,same_epoch=False)
        self.assertEqual(frames,[()])
        self.assertEqual(dropped,(33,34,133))
        self.assertEqual(interpolate(p,[sphere(33,[1,0,0])],.01)[0],[()])

    def test_force_cap_and_overlap(self):
        x=np.array([[.005,0,0],[.005,0,0],[.005,0,0],[0,0,0]])
        area=np.array([.001,0,.001,.001])
        free=np.array([True,True,False,True])
        p=[sphere(33,[0,0,0])]
        f,r=contact_forces(x,area,free,p,max_node_force=.5)
        np.testing.assert_allclose(f,[[.5,0,0],[0,0,0],[0,0,0],[0,0,0]])
        self.assertEqual(r["ambiguous_nodes"],1)
        self.assertAlmostEqual(r["max_penetration_m"],.01)
        g,_=contact_forces(x,area,free,p+[sphere(34,[0,0,0])],max_node_force=.5)
        np.testing.assert_array_equal(f,g)

    def test_boundary_area(self):
        x,_,t=build(2,2,2,(.06,)*3,Tissue(2e4,2e4,4e4,1000,0,0))
        a=boundary_areas(x,[e.indices for e in t])
        self.assertAlmostEqual(a.sum(),6*.06**2)
        center=np.all(np.isclose(x,.03),axis=1)
        self.assertEqual(a[center][0],0.)

    def test_press_and_release(self):
        frames,t,r=run_press(steps=120,cells=2,iterations=12)
        self.assertTrue(r["completed"],r["failure"])
        self.assertTrue(r["contact_observed"])
        self.assertGreater(r["peak_displacement_m"],0.)
        self.assertFalse(r["qualified_for_runtime"])
        self.assertEqual(len(frames),121)

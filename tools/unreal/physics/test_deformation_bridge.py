import unittest
import numpy as np
from deformation_bridge import transport, rest_view_direction

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.p = np.array([[1.,2.,3.]])
        self.s = np.array([np.diag([.01,.04,.09])])
    def apply(self, f):
        return transport(self.p,self.s,self.p+1,np.array([f]))
    def test_translation(self):
        a=self.apply(np.eye(3))
        np.testing.assert_array_equal(a.centers,self.p+1)
        np.testing.assert_allclose(a.covariance,self.s)
        self.assertTrue(a.valid[0])
    def test_rotation(self):
        r=np.array([[0.,-1,0],[1,0,0],[0,0,1]])
        a=self.apply(r)
        np.testing.assert_allclose(a.covariance[0],np.diag([.04,.01,.09]))
        np.testing.assert_allclose(a.rotation[0],r)
        np.testing.assert_allclose(rest_view_direction(a.rotation,[[0,1,0]]),[[1,0,0]])
    def test_shear(self):
        f=np.array([[1.,.5,0],[0,1,0],[0,0,1]])
        a=self.apply(f)
        np.testing.assert_allclose(a.covariance[0],[[.02,.02,0],[.02,.04,0],[0,0,.09]])
        np.testing.assert_allclose(a.rotation[0].T@a.rotation[0],np.eye(3),atol=1e-14)
        self.assertAlmostEqual(np.linalg.det(a.rotation[0]),1)
    def test_compression(self):
        a=self.apply(np.diag([.5,1,1]))
        np.testing.assert_allclose(a.covariance[0],np.diag([.0025,.04,.09]))
    def test_invalid_fallback(self):
        for f in (np.diag([-1,1,1]),np.diag([0,1,1]),np.diag([21,1,1]),np.full((3,3),np.nan)):
            a=self.apply(f)
            self.assertFalse(a.valid[0])
            np.testing.assert_array_equal(a.centers,self.p)
            np.testing.assert_array_equal(a.covariance,self.s)
    def test_mixed_mask(self):
        p=np.repeat(self.p,3,axis=0); s=np.repeat(self.s,3,axis=0)
        f=np.array([np.eye(3),np.diag([-1,1,1]),np.eye(3)])
        a=transport(p,s,p+1,f,np.array([True,True,False]))
        np.testing.assert_array_equal(a.valid,[True,False,False])
        np.testing.assert_array_equal(a.centers[1:],p[1:])
    def test_bad_rest(self):
        with self.assertRaises(ValueError):
            transport(self.p,-self.s,self.p,np.eye(3)[None])
    def test_no_accumulation(self):
        f=np.diag([2.,1,1]); a=self.apply(f); b=self.apply(f)
        np.testing.assert_array_equal(a.covariance,b.covariance)

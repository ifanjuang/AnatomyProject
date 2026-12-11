import unittest
import numpy as np
from layer_audit import audit
class TestAudit(unittest.TestCase):
    def test_radial_invariance(self):
        p=np.array([[.2,.1,1.],[.4,.2,2.]])
        c=np.array([np.eye(3)*.0001,np.eye(3)*.0004])
        r=audit(p,c,np.array([.5,.5]),np.array([0,1]),np.diag([1000,1000,1]))
        self.assertAlmostEqual(r['0']['sigma_pixels_major']['p50'],r['1']['sigma_pixels_major']['p50'])
    def test_invalid_depth(self):
        with self.assertRaises(ValueError): audit(np.zeros((1,3)),np.eye(3)[None],np.ones(1),np.zeros(1),np.eye(3))
    def test_center_projection(self):
        r=audit(np.array([[0,0,2.]]),np.eye(3)[None]*.0001,np.ones(1),np.zeros(1),np.diag([1000,1000,1]))
        self.assertAlmostEqual(r['0']['sigma_pixels_major']['p50'],5.)
if __name__=='__main__': unittest.main()


def test_unlabelled():
    from layer_audit import audit_unlabelled
    r=audit_unlabelled([[0,0,2]],[[.01,.02,.03]],[[1,0,0,0]],[.5],[[100,0,0],[0,100,0],[0,0,1]])
    assert r['layer_identity']=='unavailable'
    assert r['aggregate']['sigma_pixels_major']['p50']==1.

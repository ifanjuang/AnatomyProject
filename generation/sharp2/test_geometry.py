import unittest
import numpy as np
from geometry import unproject,normals,split_alpha,crop_mask
class GeometryTests(unittest.TestCase):
    def test_projection(self):
        d=np.full((9,11),3.); p=unproject(d,100); y,x=np.indices(d.shape); np.testing.assert_allclose(p[...,0]/p[...,2]*100+5,x,atol=1e-6); np.testing.assert_allclose(p[...,1]/p[...,2]*100+4,y,atol=1e-6)
    def test_plane(self):
        n=normals(np.full((9,11),3.),100); np.testing.assert_allclose(n[1:-1,1:-1],np.broadcast_to([0,0,1],(7,9,3)),atol=1e-6)
    def test_edge(self):
        d=np.ones((9,11)); d[:,5:]=4; n=normals(d,100); self.assertTrue(np.isnan(n[1:-1,4:6]).all())
    def test_alpha(self):
        a=np.array([0,.1,.5,.99]); b=split_alpha(a,4); np.testing.assert_allclose(1-(1-b)**4,a)
    def test_crop(self):
        np.testing.assert_equal(crop_mask([[0,0,1],[0,0,5],[0,0,-1]],far=3),[True,False,False])

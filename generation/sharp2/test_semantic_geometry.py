import unittest
import numpy as np
from semantic_geometry import refine
class SemanticTest(unittest.TestCase):
    def test_flat(self):
        d=np.full((20,30),3,np.float32); n=np.zeros((*d.shape,3),np.float32); n[...,2]=1
        out,r=refine(d,100,n); np.testing.assert_allclose(out,d)
    def test_boundary_and_bound(self):
        d=np.full((20,30),3,np.float32); d[:,15:]=5; d[8,8]=3.02
        n=np.zeros((*d.shape,3),np.float32); n[...,2]=1
        b=np.zeros(d.shape,bool); b[8,8]=True
        out,r=refine(d,100,n,boundaries=b); self.assertEqual(out[8,8],d[8,8]); np.testing.assert_array_equal(out[:,14:16],d[:,14:16]); self.assertLessEqual(r['max_relative_change'],.010001)
    def test_uncertainty(self):
        d=np.ones((10,10),np.float32); d[5,5]=1.01; n=np.zeros((*d.shape,3),np.float32); n[...,2]=1
        out,_=refine(d,100,n,np.ones_like(d)); np.testing.assert_array_equal(out,d)
    def test_no_normals(self):
        d=np.ones((10,10),np.float32); out,_=refine(d,100); np.testing.assert_array_equal(out,d)

import unittest
import numpy as np
from surface_bridge import compile_surface,evaluate_surface,map_surface

class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.x=np.array([[0.,0,0],[1,0,0],[0,1,0]])
        self.p=np.array([[.25,.25,.05],[.3,.25,-.04]])
        self.w=np.array([[.5,.25,.25],[.5,.25,.25]])
        self.b=self.compile()
    def compile(self,**kwargs):
        args=dict(nodes=self.x,faces=[[0,1,2]],centers=self.p,face_ids=[0,0],barycentric=self.w,confidence=[1.,1.],max_offset_m=.1)
        args.update(kwargs)
        return compile_surface(**args)
    def test_rest(self):
        q,v=map_surface(self.b,evaluate_surface(self.b,self.x))
        np.testing.assert_array_equal(q,self.p); self.assertTrue(v.all())
    def test_rigid(self):
        r=np.array([[0.,0,1],[0,1,0],[-1,0,0]]); t=np.array([3.,2,1])
        f=evaluate_surface(self.b,self.x@r.T+t)
        q,v=map_surface(self.b,f)
        np.testing.assert_allclose(q,self.p@r.T+t); np.testing.assert_allclose(f.gradients[0],r)
        self.assertTrue(v.all())
    def test_shear_and_thickness(self):
        a=np.array([[1.5,.3,0],[0,.8,0],[0,0,.7]])
        f=evaluate_surface(self.b,self.x@a.T,normal_stretch=.7)
        q,v=map_surface(self.b,f)
        np.testing.assert_allclose(q,self.p@a.T); np.testing.assert_allclose(f.gradients[0],a)
        self.assertTrue(v.all())
    def test_low_confidence(self):
        b=self.compile(confidence=[.6,1.]); self.assertEqual(b.owners.tolist(),[-1,0])
    def test_offset(self):
        b=self.compile(max_offset_m=.01); self.assertEqual(b.owners.tolist(),[-1,-1])
    def test_unbound(self):
        b=self.compile(face_ids=[-1,0]); q,v=map_surface(b,evaluate_surface(b,self.x+[1,0,0]))
        np.testing.assert_array_equal(q[0],self.p[0]); self.assertEqual(v.tolist(),[False,True])
    def test_barycentric_quantization(self):
        b=self.compile(barycentric=[[.499,.25,.25],[.499,.25,.25]])
        self.assertEqual(b.owners.tolist(),[0,0])
    def test_bad_barycentric(self):
        b=self.compile(barycentric=[[.9,.9,.9],[np.nan,0,0]])
        self.assertEqual(b.owners.tolist(),[-1,-1])
    def test_collapse(self):
        q,v=map_surface(self.b,evaluate_surface(self.b,np.zeros_like(self.x)))
        np.testing.assert_array_equal(q,self.p); self.assertFalse(v.any())
    def test_generation(self):
        other=self.compile()
        with self.assertRaises(ValueError): map_surface(other,evaluate_surface(self.b,self.x))
    def test_bad_rest(self):
        with self.assertRaises(ValueError): self.compile(nodes=np.zeros_like(self.x))
    def test_uniform_scale(self):
        b=self.compile(nodes=self.x*.01,centers=self.p*.01,max_offset_m=.001)
        f=evaluate_surface(b,self.x*.02,normal_stretch=2.)
        q,v=map_surface(b,f)
        np.testing.assert_allclose(q,self.p*.02); self.assertTrue(v.all())

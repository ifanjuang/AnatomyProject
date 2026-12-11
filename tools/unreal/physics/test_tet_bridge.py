import unittest
import numpy as np
from tet_bridge import compile_binding, evaluate_frame, map_centers, UNBOUND

class TetTests(unittest.TestCase):
    def setUp(self):
        self.x=np.array([[0.,0,0],[1,0,0],[0,1,0],[0,0,1]])
        self.t=np.array([[0,1,2,3]])
        self.p=np.array([[.2,.3,.1],[.1,.1,.1],[2,2,2]])
        self.b=compile_binding(self.x,self.t,self.p,[0,0,-1])
    def test_packed(self):
        self.assertEqual(self.b.owners.nbytes,12)
        self.assertEqual(self.b.owners[-1],UNBOUND)
        self.assertFalse(self.b.owners.flags.writeable)
    def test_affine(self):
        a=np.array([[1,.3,0],[0,.6,0],[0,0,1.5]])
        d=np.array([2.,-3,4])
        frame=evaluate_frame(self.b,self.x@a.T+d)
        self.assertEqual(frame.gradients.shape,(1,3,3))
        np.testing.assert_allclose(frame.gradients[0],a)
        p,valid=map_centers(self.b,frame)
        np.testing.assert_allclose(p[:2],self.p[:2]@a.T+d)
        np.testing.assert_array_equal(p[2],self.p[2])
        np.testing.assert_array_equal(valid,[True,True,False])
    def test_invalid_frame(self):
        for a in (np.diag([-1,1,1]),np.diag([0,1,1]),np.diag([30,1,1])):
            f=evaluate_frame(self.b,self.x@a.T)
            p,valid=map_centers(self.b,f)
            np.testing.assert_array_equal(p,self.p)
            self.assertFalse(valid.any())
    def test_nonfinite_local(self):
        x=self.x.copy(); x[3]=np.nan
        self.assertFalse(evaluate_frame(self.b,x).valid[0])
    def test_outside(self):
        with self.assertRaises(ValueError):
            compile_binding(self.x,self.t,self.p,[0,0,0])
    def test_inverted_rest(self):
        with self.assertRaises(ValueError):
            compile_binding(self.x,[[0,2,1,3]],self.p,[0,0,-1])
    def test_bad_ids(self):
        for ids in ([0.,0.,-1.],[0,1,-1],[0,0,-2]):
            with self.assertRaises(ValueError):
                compile_binding(self.x,self.t,self.p,ids)
    def test_shared_face(self):
        x=np.vstack([self.x,[1,1,1]])
        t=np.array([[0,1,2,3],[4,2,1,3]])
        p=np.array([[1/3]*3,[1/3]*3])
        b=compile_binding(x,t,p,[0,1])
        x[4]+=[.2,.1,.3]
        f=evaluate_frame(b,x)
        q,v=map_centers(b,f)
        self.assertTrue(v.all())
        np.testing.assert_allclose(q[0],q[1])
        self.assertFalse(np.allclose(f.gradients[0],f.gradients[1]))

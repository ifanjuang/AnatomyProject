import unittest,tempfile
from pathlib import Path
import numpy as np
from direct_gs import initialize,save
from ply_audit import read_vertices
from advanced_gaussians import refine
class AdvancedTests(unittest.TestCase):
    def test_budget_and_geometry(self):
        d=np.full((40,40),3,np.float32); rgb=np.full((40,40,3),128,np.uint8)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.ply';save(p,*initialize(d,rgb,100,25,sampling='uniform'));v,_=read_vertices(p, mmap=False)
            out,r=refine(v,d,rgb,100,40,subject=np.ones(d.shape,bool));self.assertLessEqual(len(out),40);self.assertGreater(len(out),len(v));np.testing.assert_allclose(out['z'],3);np.testing.assert_array_equal(out['x'][:len(v)],v['x']);self.assertEqual(r['final'],len(out))
            with self.assertRaises(ValueError):refine(v,d,rgb,100,1)
            out,r=refine(v,d,rgb,100,40,boundary=np.ones(d.shape,bool));self.assertEqual(len(out),len(v))
    def test_subject_required_and_clip(self):
        d=np.full((40,40),3,np.float32);rgb=np.full((40,40,3),128,np.uint8)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.ply';save(p,*initialize(d,rgb,100,25,sampling='uniform'));v,_=read_vertices(p, mmap=False)
            out,r=refine(v,d,rgb,100,40);np.testing.assert_array_equal(out,v)
            mask=np.zeros(d.shape,bool);mask[:, :20]=True
            out,r=refine(v,d,rgb,100,40,subject=mask);self.assertGreater(r['filled'],0);self.assertTrue(np.all(out['x'][-r['filled']:]<0))
            out,r=refine(v,d,rgb,100,40,subject=mask,far=3.001);self.assertEqual(r['filled'],0)

    def test_footprint_guard(self):
        from advanced_gaussians import footprint_allowed
        mask=np.ones((40,40),bool); mask[:,20:]=False
        p=np.array([[-.3,0,3],[-.03,0,3],[-.3,0,3]])
        np.testing.assert_array_equal(footprint_allowed(p,np.array([.03,.03,.3]),100,mask,0,3.2),[True,False,False])

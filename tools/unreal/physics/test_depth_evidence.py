import unittest
import numpy as np
from depth_evidence import decode, calibration_inputs, render_features


class EvidenceTests(unittest.TestCase):
    def run_depth(self, z, weights, cuts=(), **kw):
        z=np.array(z,float); w=np.array(weights,float); u=(z-1)/2
        f=np.array([w@u,w@(u*u),*(w@(z<=c) for c in cuts)])[None,None,:]
        return decode(f,np.array([[w.sum()]]),1,3,cuts,**kw)
    def test_single(self):
        a=self.run_depth([2],[.95]); self.assertTrue(a.valid.item())
        self.assertAlmostEqual(a.mean_m.item(),2); self.assertLess(a.std_m.item(),.003)
    def test_layers(self):
        a=self.run_depth([1.5,2.5],[.5,.45]); self.assertFalse(a.valid.item())
        self.assertGreater(a.std_m.item(),.49)
    def test_low_alpha(self):
        self.assertFalse(self.run_depth([2],[.5]).valid.item())
    def test_empty(self):
        a=self.run_depth([2],[0]); self.assertFalse(a.valid.item()); self.assertTrue(np.isnan(a.mean_m).all())
    def test_median(self):
        a=self.run_depth([1.8,2.4],[.7,.25],(1.7,1.9,2.3,2.5),max_std_m=1)
        self.assertAlmostEqual(a.median_lo_m.item(),1.7); self.assertAlmostEqual(a.median_hi_m.item(),1.9)
    def test_half_mass_uncertain(self):
        a=self.run_depth([1.5,2.5],[.5,.5],(1.4,1.6,2.4,2.6),max_std_m=1)
        self.assertAlmostEqual(a.median_lo_m.item(),1.4); self.assertAlmostEqual(a.median_hi_m.item(),2.6)
    def test_width_gate(self):
        self.assertFalse(self.run_depth([2],[1],(1.5,2.5),max_median_width_m=.2).valid.item())
    def test_invalid_moments(self):
        a=decode([[[.8,.1]]],[[1]],1,3); self.assertFalse(a.valid.item()); self.assertTrue(np.isnan(a.mean_m).all())
    def test_nonmonotonic(self):
        a=decode([[[.5,.25,.8,.2]]],[[1]],1,3,(1.5,2.5)); self.assertFalse(a.valid.item())
    def test_policy(self):
        with self.assertRaises(ValueError): self.run_depth([2],[1],(2.5,1.5))
        with self.assertRaises(ValueError): self.run_depth([2],[1],max_median_width_m=.1)
    def test_calibration_mask(self):
        a=self.run_depth([2],[1]); z,c=calibration_inputs(a,[[.8]]); self.assertEqual(c.item(),.8)
        a=self.run_depth([2],[.5]); z,c=calibration_inputs(a,[[.8]]); self.assertTrue(np.isnan(z).all()); self.assertEqual(c.item(),0)
    def test_mock_renderer(self):
        try: import torch
        except ImportError: self.skipTest('torch unavailable')
        p=torch.tensor([[0.,0.,1.5],[0.,0.,2.5]])
        def mock(means,quats,scales,opacities,features,view,K,w,h,**kw):
            np.testing.assert_allclose(features.numpy(),[[.25,.0625,1],[.75,.5625,0]])
            np.testing.assert_allclose(view.numpy(),np.eye(4)[None]); self.assertEqual(kw['render_mode'],'RGB')
            self.assertEqual(kw['near_plane'],1); self.assertFalse(kw['backgrounds'].any())
            return features[0].expand(1,h,w,3),torch.ones((1,h,w,1)),{}
        f,a=render_features(p,torch.tensor([[1.,0,0,0]]*2),torch.ones((2,3)),torch.ones(2),torch.eye(3),4,3,1,3,(2,),rasterize=mock)
        self.assertEqual(f.shape,(3,4,3)); self.assertTrue(decode(f,a,1,3,(2,)).valid.all())


if __name__=='__main__': unittest.main()

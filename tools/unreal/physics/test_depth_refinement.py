import unittest
import numpy as np
import torch
from depth_refinement import pixel_intrinsics, center_ray_variance_z, refined_decode, render_refined
from depth_evidence import decode, calibration_inputs

class RefinementTests(unittest.TestCase):
    def test_pixel_shift(self):
        K=np.array([[80.,0,12.25],[0,90.,13.75],[0,0,1.]])
        L=pixel_intrinsics(K,0,.5)
        np.testing.assert_array_equal(L[:2,2],K[:2,2]+.5)
        np.testing.assert_array_equal(pixel_intrinsics(L,.5,0),K)
        with self.assertRaises(ValueError): pixel_intrinsics(K,1,0)
    def test_isotropic_off_axis(self):
        p=torch.tensor([[3.,0,4.]],dtype=torch.float64)
        q=torch.tensor([[1.,0,0,0]],dtype=p.dtype); s=torch.full_like(p,.1)
        self.assertAlmostEqual(center_ray_variance_z(p,q,s).item(),.0064)
    def test_rotated_reference(self):
        angle=.63; c=np.cos(angle); sn=np.sin(angle)
        R=np.array([[c,0,sn],[0,1,0],[-sn,0,c]])
        p=np.array([[1.,.3,2.]]); s=np.array([[.03,.1,.4]])
        q=np.array([[np.cos(angle/2),0,np.sin(angle/2),0]])
        S=R@np.diag(s[0]**2)@R.T; d=p[0]/np.linalg.norm(p[0]); expected=d[2]**2/(d@np.linalg.solve(S,d))
        self.assertAlmostEqual(center_ray_variance_z(*map(torch.from_numpy,(p,q,s))).item(),expected,places=14)
    def test_invalid_ray(self):
        with self.assertRaises(ValueError): center_ray_variance_z(torch.zeros((1,3)),torch.tensor([[1.,0,0,0]]),torch.ones((1,3)))
    def test_long_clip(self):
        a=decode([[[.5,.25]]],[[1]],1,31); self.assertFalse(a.valid.item())
        b=refined_decode([[[.5,.25,0,0]]],[[1]],(15,17)); self.assertTrue(b.valid.item()); self.assertAlmostEqual(b.mean_m.item(),16.)
    def test_outside_window(self):
        a=refined_decode([[[.5,.25,.02,0]]],[[1]],(1,3)); self.assertFalse(a.valid.item()); self.assertAlmostEqual(a.outside_fraction.item(),.02)
        z,c=calibration_inputs(a,[[.9]]); self.assertTrue(np.isnan(z).all()); self.assertEqual(c.item(),0)
    def test_thick(self):
        a=refined_decode([[[.5,.25,0,.01]]],[[1]],(1,3),max_combined_std_m=.03)
        self.assertFalse(a.valid.item()); self.assertAlmostEqual(a.thickness_std_m.item(),.2)
        self.assertGreater(a.combined_std_m.item(),.2)
    def test_invalid_extra(self):
        for f in ([.5,.25,-.1,0],[.5,.25,0,-1],[.5,.25,np.nan,0]):
            with np.errstate(invalid='ignore'):
                self.assertFalse(refined_decode([[f]],[[1]],(1,3)).valid.item())
    def test_mock_clip_and_features(self):
        p=torch.tensor([[0.,0,2.],[0,0,20.],[0,0,0.]])
        q=torch.tensor([[1.,0,0,0]]*3); s=torch.ones_like(p)*.1
        def mock(means,quats,scales,opacities,f,view,K,w,h,**kw):
            self.assertEqual(kw['near_plane'],.1); self.assertEqual(kw['far_plane'],30.)
            self.assertEqual(K[0,0,2].item(),.5)
            np.testing.assert_allclose(f.numpy(),[[.5,.25,1,0,.0025],[1,1,0,1,.0025],[0,0,1,1,0]],rtol=1e-6)
            return f[0].expand(1,h,w,5),torch.ones((1,h,w,1)),{}
        f,a=render_refined(p,q,s,torch.ones(3),torch.eye(3),2,2,clip=(.1,30),window=(1,3),source_pixel_center=0,cuts=(2,),rasterize=mock)
        e=refined_decode(f,a,(1,3),(2,)); self.assertTrue(e.valid.all())
    def test_bad_window(self):
        with self.assertRaises(ValueError): render_refined(None,None,None,None,None,2,2,clip=(1,3),window=(.5,2),source_pixel_center=0)

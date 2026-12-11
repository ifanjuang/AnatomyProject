import unittest
import numpy as np
from gs_calibration import calibrate

class CalibrationTests(unittest.TestCase):
    def setUp(self):
        v,u=np.indices((64,64)); self.a=1.+.002*u+.003*v+.02*np.sin(u*.2); self.b=1.5*self.a
        self.K=np.array([[80.,0,31.5],[0,80.,31.5],[0,0,1.]])
        self.w=np.ones_like(self.a); self.r=np.ones_like(self.a,dtype=int)
    def fit(self,**kw):
        args=dict(source_z=self.a,target_z=self.b,source_K=self.K,target_K=self.K,confidence=self.w,regions=self.r,max_error_m=.01,max_reprojection_px=.5,block=8)
        args.update(kw); return calibrate(**args)
    def test_scale(self):
        a=self.fit(); self.assertTrue(a.accepted); self.assertEqual(a.mode,'scale'); self.assertAlmostEqual(a.scale,1.5)
    def test_spatial_holdout(self):
        a=self.fit(); self.assertEqual(a.reports['scale']['test_count'],1024)
    def test_depth_bias(self):
        self.b+=.4*np.sin(np.indices(self.a.shape)[1]*.3); self.assertFalse(self.fit().accepted)
    def test_bad_focal(self):
        K=self.K.copy(); K[0,0]*=1.8; self.assertFalse(self.fit(target_K=K).accepted)
    def test_region(self):
        self.r[:16]=2; self.b[:16]*=1.2; a=self.fit(); self.assertFalse(a.accepted); self.assertFalse(a.reports['scale']['regions'][2]['qualified'])
    def test_missing(self):
        self.w[:]=0; self.assertFalse(self.fit().accepted)
    def test_unknown(self):
        self.r[:]=0; self.assertFalse(self.fit().accepted)
    def test_outliers(self):
        self.b[::10,::10]*=3; self.assertTrue(self.fit().accepted)
    def test_limits(self):
        self.b*=5; self.assertFalse(self.fit().accepted)
    def test_invalid_confidence(self):
        self.w[0,0]=np.nan
        with self.assertRaises(ValueError): self.fit()
    def test_similarity(self):
        # Same-image pinhole model: a z translation on a constant-depth plane
        # can preserve pixels if target focal scales by the depth ratio.
        # A lateral translation is observable when principal point shifts.
        self.a[:]=2.; self.b[:]=2.; K=self.K.copy(); K[0,2]+=2.
        a=self.fit(target_K=K); self.assertTrue(a.accepted); self.assertEqual(a.mode,'similarity'); np.testing.assert_allclose(a.translation,[-.05,0,0],atol=1e-10)

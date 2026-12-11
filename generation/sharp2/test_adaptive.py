import unittest
import numpy as np
from adaptive import sample
from direct_gs import initialize

class AdaptiveTests(unittest.TestCase):
    def test_budget_and_repeatability(self):
        rng=np.random.default_rng(8); d=np.ones((128,192),np.float32)*3
        rgb=np.zeros(d.shape+(3,),np.uint8); rgb[:,96:]=rng.integers(0,256,(128,96,3),dtype=np.uint8)
        valid=np.ones(d.shape,bool)
        a=sample(d,rgb,valid,1200); b=sample(d,rgb,valid,1200)
        for p,q in zip(a,b): np.testing.assert_array_equal(p,q)
        x,y,wx,wy=a
        self.assertLessEqual(len(x),1200); self.assertGreater(len(x),950)
        self.assertGreater(np.sum(x>=96),np.sum(x<96)); self.assertEqual(len(set(zip(x,y))),len(x))
        self.assertTrue(np.all(wx>=1)); self.assertTrue(np.all(wy>=1))
    def test_invalid_centres_and_thin_regions(self):
        d=np.full((64,64),np.nan,np.float32); d[:,3]=1
        rgb=np.zeros(d.shape+(3,),np.uint8)
        x,y,*_=sample(d,rgb,np.isfinite(d),100)
        self.assertGreater(len(x),0); self.assertTrue(np.all(x==3))
    def test_clipping_and_all_invalid(self):
        d=np.ones((64,64),np.float32); d[:32]=10; rgb=np.zeros(d.shape+(3,),np.uint8)
        p,_,s,q=initialize(d,rgb,100,128,0,5)
        self.assertTrue(np.all(p[:,2]==1)); self.assertTrue(np.all(s>0)); np.testing.assert_allclose(np.linalg.norm(q,axis=1),1,atol=1e-6)
        p,*_=initialize(d,rgb,100,128,20,30); self.assertEqual(len(p),0)
    def test_full_resolution_under_budget(self):
        d=np.ones((3,5),np.float32); rgb=np.zeros(d.shape+(3,),np.uint8)
        p,*_=initialize(d,rgb,100,15); self.assertEqual(len(p),15)

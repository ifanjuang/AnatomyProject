import unittest,tempfile
from pathlib import Path
import numpy as np
from direct_gs import initialize,save,check_max_stretch
class DirectTests(unittest.TestCase):
    def test_plane(self):
        d=np.full((20,30),2,np.float32); rgb=np.zeros((20,30,3),np.uint8)
        xyz,c,s,q=initialize(d,rgb,100,100)
        self.assertLessEqual(len(xyz),100); np.testing.assert_allclose(xyz[:,2],2); np.testing.assert_allclose(q[:,0],1); self.assertTrue((s[:,2]<s[:,0]).all())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.ply'; save(p,xyz,c,s,q); head,body=p.read_bytes().split(b'end_header\n',1); self.assertEqual(len(body),len(xyz)*17*4)
    def test_clip(self):
        d=np.array([[1,2],[np.nan,4]],np.float32); rgb=np.zeros((2,2,3),np.uint8)
        xyz,*_=initialize(d,rgb,100,10,1.5,3); self.assertEqual(len(xyz),1); self.assertEqual(xyz[0,2],2)

class MaxStretchTests(unittest.TestCase):
    def ramp(self):
        # Steep but continuous slope: each step stays under the 5% depth-edge threshold.
        d=np.tile(2*1.03**np.arange(30,dtype=np.float32),(20,1)); rgb=np.zeros((20,30,3),np.uint8)
        return d,rgb
    def test_default_is_four(self):
        d,rgb=self.ramp()
        for a,b in zip(initialize(d,rgb,1000,600,sampling='surface'),initialize(d,rgb,1000,600,sampling='surface',max_stretch=4)): np.testing.assert_array_equal(a,b)
    def test_higher_cap_only_widens_footprints(self):
        d,rgb=self.ramp()
        low=initialize(d,rgb,1000,600,sampling='surface'); high=initialize(d,rgb,1000,600,sampling='surface',max_stretch=8)
        np.testing.assert_array_equal(low[0],high[0]); np.testing.assert_array_equal(low[1],high[1])
        self.assertTrue((high[2]>=low[2]-1e-7).all()); self.assertGreater(high[2].max(),low[2].max()*1.5)
    def test_rejects_invalid_or_ignored_value(self):
        for bad in (0.5,float('nan'),float('inf')):
            with self.assertRaises(ValueError): check_max_stretch(bad,'direct','surface')
        for quality,sampling in (('direct','adaptive'),('enhanced','surface')):
            with self.assertRaises(ValueError): check_max_stretch(8,quality,sampling)
            check_max_stretch(4,quality,sampling)
        check_max_stretch(8,'direct','surface-native')

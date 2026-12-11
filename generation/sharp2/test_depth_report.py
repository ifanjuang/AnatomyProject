import unittest
import numpy as np
from depth_report import compare,grade_options
from direct_gs import initialize

class DepthReportTests(unittest.TestCase):
    def test_profiles(self):
        self.assertEqual(grade_options('auto','image')['grade_curve'],'histogram')
        self.assertEqual(grade_options('auto','video')['grade_min_slope'],1.)
        self.assertEqual(grade_options('legacy','image')['grade_min_slope'],1.)
        with self.assertRaises(ValueError):grade_options('other','image')
    def test_metric_offset_detected(self):
        d=np.full((17,21),3.,np.float32); rgb=np.zeros((17,21,3),np.uint8)
        xyz,*_=initialize(d,rgb,20,357,sampling='uniform')
        r=compare(d,20,xyz*3.4,np.full(len(xyz),4.))
        self.assertAlmostEqual(r['front_to_reference_ratio']['median'],3.4,places=5)
        self.assertGreater(r['matched_cells'],300)
    def test_foreground_collapse_detected(self):
        d=np.full((20,20),6.,np.float32); d[:, :10]=2.; rgb=np.zeros((20,20,3),np.uint8)
        xyz,*_=initialize(d,rgb,20,400,sampling='uniform'); xyz[xyz[:,2]==2]*=.001
        r=compare(d,20,xyz,np.full(len(xyz),4.))
        self.assertAlmostEqual(r['gaussian_fraction_below_0_1x_reference_p01'],.5)
        self.assertLess(r['front_to_reference_ratio']['p05'],.01)
    def test_empty_proxy(self):
        r=compare(np.ones((4,4)),2,np.array([[0,0,-1]]),[4])
        self.assertIsNone(r['front_to_reference_ratio'])

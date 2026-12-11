import unittest
import numpy as np
from calibration import calibrate
from fusion import classify,fill_candidates
class TestCalibrationFusion(unittest.TestCase):
    def test_scale(self):
        self.assertEqual(calibrate(np.full((3,3),2.),2,(0,1),(2,1),4),(2.,2.))
    def test_invalid(self):
        with self.assertRaises(ValueError): calibrate(np.zeros((3,3)),2,(0,1),(2,1),4)
    def test_visibility(self):
        p=np.array([[0,0,2],[0,0,3],[0,0,1],[100,0,2]])
        d=np.full((3,3),2.)
        np.testing.assert_array_equal(classify(p,d,2,np.eye(4)),[1,2,3,0])
        np.testing.assert_array_equal(fill_candidates(p,d,2,np.eye(4)),[False,True,False,True])
    def test_pose(self):
        pose=np.eye(4); pose[0,3]=5
        np.testing.assert_array_equal(classify([[5,0,2]],np.full((3,3),2.),2,pose),[1])

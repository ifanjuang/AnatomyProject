import unittest
import numpy as np
from camera_alignment import validate_pair

class CameraAlignmentTest(unittest.TestCase):
    def test_pair(self):
        k=np.array([[800,0,400],[0,800,300],[0,0,1.]])
        a=dict(K=k,R=np.eye(3),t=[0,0,0]); b=dict(K=k,R=np.eye(3),t=[-1,0,0]); rng=np.random.default_rng(42)
        x=rng.uniform([-1,-1,4],[1,1,8],(100,3))
        def project(t):
            q=(x+t)@k.T; return q[:,:2]/q[:,2:]
        pa=project(np.zeros(3)); pb=project(np.array(b['t']))
        self.assertTrue(validate_pair(a,b,pa,pb)['pose_verified'])
        self.assertFalse(validate_pair(a,b,pa,pb+[0,30])['pose_verified'])
        self.assertFalse(validate_pair(a,a,pa,pa)['pose_verified'])
    def test_invalid(self):
        with self.assertRaises(ValueError): validate_pair(dict(K=np.eye(3),R=np.zeros((3,3)),t=[0,0,0]),{},[],[])

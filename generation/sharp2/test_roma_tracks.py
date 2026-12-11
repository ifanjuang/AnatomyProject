import unittest
import numpy as np
from roma_tracks import triangulate_pair

class TrackTests(unittest.TestCase):
    def test_triangulates_known_pair(self):
        K=np.array([[1000.,0,320.],[0,1000.,240.],[0,0,1.]])
        R=np.eye(3);t1=np.zeros(3);t2=np.array([-1.,0,0])
        p1=np.array([[320.,240.],[420.,240.]])
        # world points (0,0,5),(.5,0,5); second camera center is (1,0,0)
        p2=np.array([[120.,240.],[220.,240.]])
        xyz,good,err=triangulate_pair(K,R,t1,K,R,t2,p1,p2,min_parallax_deg=.1)
        self.assertTrue(good.all());self.assertLess(err.max(),1e-6)
        self.assertTrue(np.allclose(xyz[0],[0,0,5],atol=1e-5))
        self.assertTrue(np.allclose(xyz[1],[.5,0,5],atol=1e-5))

if __name__=='__main__':unittest.main()

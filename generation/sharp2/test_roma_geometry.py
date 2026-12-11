import unittest,numpy as np
from roma_geometry import sampson_error,spatial_coverage,sparse_confidence_map
class RomaGeometryTests(unittest.TestCase):
    def test_sampson_perfect(self):
        # F for horizontal epipolar lines: x2^T F x1 = y2-y1.
        F=np.array([[0,0,0],[0,0,-1],[0,1,0]],float);a=np.array([[10,20],[30,40]],float);b=np.array([[12,20],[35,40]],float)
        self.assertTrue(np.all(sampson_error(F,a,b)<1e-8))
    def test_sparse_map(self):
        p=np.array([[10,10],[90,90]],float);m=sparse_confidence_map(p,np.ones(2),np.ones(2,bool),(100,100),out_max=50,radius=1);self.assertGreater(m.max(),.9);self.assertGreater(spatial_coverage(p,(100,100),cells=2),0)
if __name__=='__main__':unittest.main()

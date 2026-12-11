import unittest
from tissue_field import *

class TissueTests(unittest.TestCase):
    def setUp(self):
        self.t=Tissue(1000,100,2000,1000,4,0)
    def test_partition(self):
        for i in range(1001):
            w=layer_weights(i/1000)
            self.assertAlmostEqual(sum(w),1)
            self.assertTrue(all(0<=v<=1 for v in w))
        self.assertEqual(layer_weights(0),(1,0,0))
        self.assertEqual(layer_weights(1),(0,0,1))
    def test_continuity(self):
        for x in (.60,.88):
            a=layer_weights(x-1e-6)
            b=layer_weights(x+1e-6)
            self.assertLess(max(abs(i-j) for i,j in zip(a,b)),1e-4)
    def test_direction(self):
        self.assertAlmostEqual(directional_modulus(self.t,1),1000)
        self.assertAlmostEqual(directional_modulus(self.t,0),100)
    def test_resolution(self):
        c=edge_compliance(self.t,1,.1,.01)
        self.assertAlmostEqual(2*edge_compliance(self.t,1,.05,.01),c)
        self.assertAlmostEqual(volume_compliance(self.t,.001),.001/2000)
    def test_depth(self):
        self.assertAlmostEqual(depth(.02,.03),.4)
        with self.assertRaises(ValueError): depth(0,0)
    def test_mix(self):
        b=Tissue(100,10,200,900,2,1)
        m=mix_tissues([self.t,b],[.5,.5])
        self.assertAlmostEqual(m.radial_modulus,100000**.5)
        self.assertAlmostEqual(m.density,950)

if __name__=="__main__":
    unittest.main()

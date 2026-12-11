import unittest
from material_field import smootherstep, radial_weight, blend

class MaterialTests(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(smootherstep(0),0)
        self.assertEqual(smootherstep(1),1)
        self.assertAlmostEqual(smootherstep(.5),.5)
    def test_monotonic(self):
        a=[radial_weight(i/100,0,1) for i in range(101)]
        self.assertTrue(all(x>=y for x,y in zip(a,a[1:])))
    def test_log_blend(self):
        self.assertAlmostEqual(blend([1,100],[1,1],True),10)
    def test_unassigned(self):
        with self.assertRaises(ValueError):
            blend([1,2],[0,0])

if __name__ == "__main__":
    unittest.main()

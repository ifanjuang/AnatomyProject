import unittest
import numpy as np
from optics import rectify,coefficients
class OpticsTests(unittest.TestCase):
    def test_identity(self):
        a=np.zeros((20,30,3),np.uint8); self.assertIs(rectify(a,None),a); self.assertIs(rectify(a,30,'brown'),a)
    def test_validation(self):
        with self.assertRaises(ValueError): coefficients('nan,0,0,0,0')
        with self.assertRaises(ValueError): rectify(np.zeros((20,30,3)),None,'brown')
    def test_rectify(self):
        a=np.arange(20*30*3,dtype=np.uint8).reshape(20,30,3)
        b=rectify(a,30,'brown','-0.1,0,0,0,0'); self.assertEqual(a.shape,b.shape); self.assertFalse(np.array_equal(a,b))
        with self.assertRaises(ValueError): rectify(a,30,'brown','0.3,0,0,0,0')

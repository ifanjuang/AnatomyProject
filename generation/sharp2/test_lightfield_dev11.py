import unittest
import numpy as np
from lichtfeld_lightfield import quilt_offsets,focus_shift_px

class LightFieldTests(unittest.TestCase):
    def test_offsets_are_symmetric(self):
        x=quilt_offsets(5,2.0);self.assertTrue(np.allclose(x,[-1,-.5,0,.5,1]))
    def test_focus_shift(self):
        # fy=500 for height=1000 and fov=90; b=.1,d=2 -> 25 px
        self.assertAlmostEqual(focus_shift_px(.1,2,1000,90),25.,places=6)

if __name__=='__main__':unittest.main()

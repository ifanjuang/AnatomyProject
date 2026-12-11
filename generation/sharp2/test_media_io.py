import unittest
import numpy as np
from PIL import Image
from media_io import upright_frame,upright_rgb

class MediaTests(unittest.TestCase):
    def test_16bit(self):
        a=np.array([[0,32768,65535]],np.uint16); rgb=upright_rgb(Image.fromarray(a))
        np.testing.assert_array_equal(rgb[0,:,0],[0,128,255])
    def test_video_rotation(self):
        a=np.arange(18,dtype=np.uint8).reshape(2,3,3)
        class Frame:
            rotation=90
            def to_ndarray(self,format):return a
        np.testing.assert_array_equal(upright_frame(Frame()),np.rot90(a))

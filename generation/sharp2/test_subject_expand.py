import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from subject_expand import expand
class T(unittest.TestCase):
    def test_expands_matching_segment(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);seed=np.zeros((20,20),np.uint8);seed[8:12,8:12]=255;Image.fromarray(seed).save(r/'s.png')
            seg=np.zeros((2,20,20),bool);seg[0,5:15,5:15]=1;seg[1,:,:]=1;np.savez(r/'sam.npz',segments=seg,segment_scores=np.array([.9,.9]))
            m,rep=expand(r/'s.png',r/'sam.npz',erode_pixels=0);self.assertGreater(m.sum(),16);self.assertEqual(len(rep['segments_selected']),1)
if __name__=='__main__':unittest.main()

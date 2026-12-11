import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from subject_propagation import propagate
class T(unittest.TestCase):
    def test_identity(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);m=np.zeros((20,20),np.uint8);m[5:15,5:15]=255;Image.fromarray(m).save(r/'m.png')
            h=w=10;ys,xs=np.mgrid[:h,:w];warp=np.stack((xs/(w-1)*2-1,ys/(h-1)*2-1),-1).astype(np.float32);np.savez(r/'d.npz',warp_ba=warp,overlap_ba=np.ones((h,w),np.float32),candidate_size=np.array([20,20]))
            out,rep=propagate(r/'m.png',r/'d.npz',(20,20),.5,0);self.assertGreater(out.sum(),20);self.assertLess(out.sum(),120)
if __name__=='__main__':unittest.main()

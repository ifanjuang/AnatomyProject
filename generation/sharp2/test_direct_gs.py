import unittest,tempfile
from pathlib import Path
import numpy as np
from direct_gs import initialize,save
class DirectTests(unittest.TestCase):
    def test_plane(self):
        d=np.full((20,30),2,np.float32); rgb=np.zeros((20,30,3),np.uint8)
        xyz,c,s,q=initialize(d,rgb,100,100)
        self.assertLessEqual(len(xyz),100); np.testing.assert_allclose(xyz[:,2],2); np.testing.assert_allclose(q[:,0],1); self.assertTrue((s[:,2]<s[:,0]).all())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.ply'; save(p,xyz,c,s,q); head,body=p.read_bytes().split(b'end_header\n',1); self.assertEqual(len(body),len(xyz)*17*4)
    def test_clip(self):
        d=np.array([[1,2],[np.nan,4]],np.float32); rgb=np.zeros((2,2,3),np.uint8)
        xyz,*_=initialize(d,rgb,100,10,1.5,3); self.assertEqual(len(xyz),1); self.assertEqual(xyz[0,2],2)

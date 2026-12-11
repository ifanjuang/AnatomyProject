import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from global_scene_scale import calibrate,depth_consistency,pose_from_global_scale

class GlobalScaleTests(unittest.TestCase):
    def test_calibrate(self):
        r=calibrate([{'accepted':True,'translation_scale':2.0},{'accepted':True,'translation_scale':2.1}])
        self.assertTrue(r['accepted']);self.assertAlmostEqual(r['meters_per_vggt_unit'],2.05,places=2)
    def test_rear_depth_and_pose(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);im=r/'i.png';Image.new('RGB',(16,16)).save(im);Image.new('L',(16,16),255).save(r/'m.png')
            ext=np.zeros((2,3,4),np.float32);ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1;ext[1,0,3]=1
            intr=np.tile(np.eye(3,dtype=np.float32),(2,1,1));intr[:,0,0]=intr[:,1,1]=10
            d=np.ones((2,16,16),np.float32)*5;conf=np.ones_like(d)
            np.savez(r/'g.npz',extrinsics=ext,intrinsics=intr,depth=d,depth_conf=conf)
            cams={'images':[str(im),str(im)],'image_resolution':16,'mode':'balanced','preprocessed_hw':[16,16]};(r/'c.json').write_text(json.dumps(cams))
            np.savez(r/'dp.npz',depth=np.ones((16,16),np.float32)*10,focallength_px=10.)
            dc=depth_consistency(r/'dp.npz',1.0,r/'m.png',r/'g.npz',r/'c.json',1,2.0)
            self.assertTrue(dc['accepted'],dc)
            cal={'accepted':True,'meters_per_vggt_unit':2.0,'relative_mad':0.,'confidence':1.0}
            ps=pose_from_global_scale(r/'g.npz',0,1,cal,dc);self.assertTrue(ps['accepted']);self.assertAlmostEqual(ps['candidate_from_anchor_t_m'][0],2.0,places=5)
if __name__=='__main__':unittest.main()

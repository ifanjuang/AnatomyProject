import tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image

from pose_scale import solve


class PoseScaleFormulaTests(unittest.TestCase):
    def test_known_metric_baseline_is_recovered(self):
        """Synthetic pinhole scene: VGGT t=1 unit, true metric baseline=0.20 m."""
        with tempfile.TemporaryDirectory() as td:
            r=Path(td)
            w,h,f=160,120,100.0
            anchor=r/'a.png'; cand=r/'b.png'
            Image.new('RGB',(w,h),(128,128,128)).save(anchor)
            Image.new('RGB',(w,h),(128,128,128)).save(cand)

            za=2.0
            true_scale=0.20
            da=np.full((h,w),za,np.float32)
            db=np.full((h,w),za,np.float32)
            np.savez(r/'da.npz',depth=da,focallength_px=np.float32(f))
            np.savez(r/'db.npz',depth=db,focallength_px=np.float32(f))

            # Points stay away from the border. Translation +X in candidate camera
            # shifts the image by f * baseline / Z = 10 px.
            xs=np.linspace(30,110,8)
            ys=np.linspace(25,95,6)
            ka=np.array([(x,y) for y in ys for x in xs],np.float64)
            kb=ka.copy(); kb[:,0]+=f*true_scale/za
            n=len(ka)
            np.savez(r/'roma.npz',kpts_anchor=ka,kpts_candidate=kb,
                     weights=np.ones(n,np.float32),inlier=np.ones(n,bool))

            ext=np.zeros((2,3,4),np.float64)
            ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1.0
            ext[1,0,3]=1.0  # one VGGT scene unit
            intr=np.tile(np.eye(3,dtype=np.float64),(2,1,1))
            intr[:,0,0]=intr[:,1,1]=f
            depth=np.full((2,h,w),5.0,np.float32)
            conf=np.ones_like(depth)
            np.savez(r/'g.npz',extrinsics=ext,intrinsics=intr,depth=depth,depth_conf=conf)

            out=solve(anchor,cand,r/'da.npz',r/'db.npz',r/'roma.npz',r/'g.npz',0,1,
                      min_matches=30,max_reproj_px=.25,max_depth_rel=.01)
            self.assertTrue(out['accepted'],out)
            self.assertAlmostEqual(out['translation_scale'],true_scale,places=5)
            self.assertAlmostEqual(out['candidate_from_anchor_t_m'][0],true_scale,places=5)
            self.assertGreater(out['reprojection_inlier_ratio'],.99)
            self.assertGreater(out['candidate_depth_consistency_ratio'],.99)

    def test_global_reuse_requires_two_independent_calibrators(self):
        from global_scene_scale import calibrate
        one=calibrate([{'accepted':True,'translation_scale':2.0}])
        self.assertFalse(one['accepted'])
        self.assertEqual(one['reason'],'insufficient_front_scale_calibrators')
        two=calibrate([{'accepted':True,'translation_scale':2.0},
                       {'accepted':True,'translation_scale':2.02}])
        self.assertTrue(two['accepted'],two)


if __name__=='__main__':
    unittest.main()

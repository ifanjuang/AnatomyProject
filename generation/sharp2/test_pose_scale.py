import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from pose_scale import solve
class T(unittest.TestCase):
    def test_metric_translation(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);w=h=200;f=150.;Image.new('RGB',(w,h)).save(r/'a.png');Image.new('RGB',(w,h)).save(r/'b.png')
            da=np.ones((h,w),np.float32)*5;db=np.ones((h,w),np.float32)*5
            # Camera B translated +0.5m in camera-from-anchor t; scene plane remains around z=5.
            np.savez(r/'da.npz',depth=da,focallength_px=f);np.savez(r/'db.npz',depth=db,focallength_px=f)
            xs=np.linspace(40,160,10);ys=np.linspace(40,160,10);ka=np.array([(x,y) for y in ys for x in xs],float);tmetric=np.array([.5,0,0]);X=np.column_stack(((ka[:,0]-(w-1)/2)*5/f,(ka[:,1]-(h-1)/2)*5/f,np.full(len(ka),5.)));Y=X+tmetric
            kb=np.column_stack((f*Y[:,0]/Y[:,2]+(w-1)/2,f*Y[:,1]/Y[:,2]+(h-1)/2))
            np.savez(r/'roma.npz',kpts_anchor=ka,kpts_candidate=kb,weights=np.ones(len(ka)),inlier=np.ones(len(ka),np.uint8))
            ext=np.zeros((1,2,3,4),np.float32);ext[0,:,0,0]=1;ext[0,:,1,1]=1;ext[0,:,2,2]=1;ext[0,1,0,3]=1 # arbitrary VGGT translation unit; scale should be .5
            intr=np.tile(np.eye(3,dtype=np.float32),(1,2,1,1));intr[...,0,0]=100;intr[...,1,1]=100;d=np.ones((1,2,4,4,1),np.float32)*5;c=np.ones_like(d);np.savez(r/'g.npz',extrinsics=ext,intrinsics=intr,depth=d,depth_conf=c)
            q=solve(r/'a.png',r/'b.png',r/'da.npz',r/'db.npz',r/'roma.npz',r/'g.npz',0,1);self.assertTrue(q['accepted']);self.assertAlmostEqual(q['translation_scale'],.5,places=2)

    def test_metric_scale_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);w=h=200;f=150.;Image.new('RGB',(w,h)).save(r/'a.png');Image.new('RGB',(w,h)).save(r/'b.png')
            # Stored depth is 2.5 but scale 2 makes it 5 m.
            da=np.ones((h,w),np.float32)*2.5;db=np.ones((h,w),np.float32)*2.5;np.savez(r/'da.npz',depth=da,focallength_px=f);np.savez(r/'db.npz',depth=db,focallength_px=f)
            xs=np.linspace(40,160,10);ys=np.linspace(40,160,10);ka=np.array([(x,y) for y in ys for x in xs],float);X=np.column_stack(((ka[:,0]-(w-1)/2)*5/f,(ka[:,1]-(h-1)/2)*5/f,np.full(len(ka),5.)));Y=X+np.array([.5,0,0]);kb=np.column_stack((f*Y[:,0]/Y[:,2]+(w-1)/2,f*Y[:,1]/Y[:,2]+(h-1)/2));np.savez(r/'roma.npz',kpts_anchor=ka,kpts_candidate=kb,weights=np.ones(len(ka)),inlier=np.ones(len(ka),np.uint8))
            ext=np.zeros((1,2,3,4),np.float32);ext[0,:,0,0]=1;ext[0,:,1,1]=1;ext[0,:,2,2]=1;ext[0,1,0,3]=1;intr=np.tile(np.eye(3,dtype=np.float32),(1,2,1,1));intr[...,0,0]=100;intr[...,1,1]=100;d=np.ones((1,2,4,4,1),np.float32);np.savez(r/'g.npz',extrinsics=ext,intrinsics=intr,depth=d,depth_conf=np.ones_like(d))
            q=solve(r/'a.png',r/'b.png',r/'da.npz',r/'db.npz',r/'roma.npz',r/'g.npz',0,1,anchor_metric_scale=2,candidate_metric_scale=2);self.assertTrue(q['accepted']);self.assertAlmostEqual(q['translation_scale'],.5,places=2)

if __name__=='__main__':unittest.main()

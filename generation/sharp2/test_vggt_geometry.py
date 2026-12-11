import tempfile,unittest
from pathlib import Path
import numpy as np
from vggt_geometry import load_geometry,relative_camera,scale_invariant_pose_metrics

class GeometryTests(unittest.TestCase):
    def test_load_and_relative(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'g.npz'; ext=np.zeros((1,2,3,4),np.float32); ext[0,:,0,0]=1; ext[0,:,1,1]=1; ext[0,:,2,2]=1; ext[0,1,0,3]=-1
            intr=np.tile(np.eye(3,dtype=np.float32),(1,2,1,1)); intr[...,0,0]=100;intr[...,1,1]=100
            d=np.ones((1,2,4,5,1),np.float32)*5;c=np.ones_like(d)
            np.savez(p,extrinsics=ext,intrinsics=intr,depth=d,depth_conf=c)
            g=load_geometry(p); self.assertEqual(g['depth'].shape,(2,4,5))
            r,t=relative_camera(g['extrinsics'][0],g['extrinsics'][1]); self.assertTrue(np.allclose(r,np.eye(3))); self.assertTrue(np.allclose(t,[-1,0,0]))
            m=scale_invariant_pose_metrics(g['extrinsics'],g['depth']); self.assertAlmostEqual(m[1]['baseline_depth_ratio'],.2)
if __name__=='__main__':unittest.main()

class NativeIntrinsicsTests(unittest.TestCase):
    def test_native_mapping(self):
        import json,tempfile
        from pathlib import Path
        from PIL import Image
        from vggt_geometry import native_intrinsics
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);im=r/'a.png';Image.new('RGB',(600,400)).save(im)
            # balanced 512 for 3:2 => H=416,W=624, no padding for a single image
            cam=r/'c.json';cam.write_text(json.dumps({'images':[str(im)],'intrinsics':[[[624.,0,312.],[0,416.,208.],[0,0,1.]]],
                'image_resolution':512,'mode':'balanced','preprocessed_hw':[416,624]}))
            x=native_intrinsics(cam,0)
            self.assertAlmostEqual(x['fx'],600.,places=4);self.assertAlmostEqual(x['fy'],400.,places=4)
            self.assertAlmostEqual(x['cx'],300.,places=4);self.assertAlmostEqual(x['cy'],200.,places=4)

class NativeIntrinsicsPaddingTests(unittest.TestCase):
    def test_batch_padding_and_center_crop_map_back_to_native_center(self):
        import json
        from PIL import Image
        from vggt_geometry import native_intrinsics
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)
            wide=r/'wide.png'; tall=r/'tall.png'
            Image.new('RGB',(1000,200)).save(wide)
            Image.new('RGB',(200,1000)).save(tall)
            # After the official aspect clamp these are 400x200 and 200x400.
            # balanced@512 gives 720x368 and 368x720, then center-pads both to 720x720.
            Ks=[
                [[720.,0,360.],[0,368.,360.],[0,0,1.]],
                [[368.,0,360.],[0,720.,360.],[0,0,1.]],
            ]
            cam=r/'c.json';cam.write_text(json.dumps({
                'images':[str(wide),str(tall)],'intrinsics':Ks,
                'image_resolution':512,'mode':'balanced','preprocessed_hw':[720,720]}))
            a=native_intrinsics(cam,0);b=native_intrinsics(cam,1)
            self.assertAlmostEqual(a['cx'],500.,places=4);self.assertAlmostEqual(a['cy'],100.,places=4)
            self.assertAlmostEqual(b['cx'],100.,places=4);self.assertAlmostEqual(b['cy'],500.,places=4)
            self.assertAlmostEqual(a['fx'],400.,places=4);self.assertAlmostEqual(a['fy'],200.,places=4)
            self.assertAlmostEqual(b['fx'],200.,places=4);self.assertAlmostEqual(b['fy'],400.,places=4)

import json, tempfile, subprocess, sys, unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from native_detail import upsample,native_camera
from engine import depth_signature,seal_depth
from ply_audit import read_vertices,columns

class NativeTests(unittest.TestCase):
    def test_constant_plane_and_strips(self):
        d=np.full((3,4),2,np.float32);lo=np.zeros((3,4,3),np.uint8);hi=np.zeros((9,12,3),np.uint8)
        a=upsample(d,lo,hi,rows=1);b=upsample(d,lo,hi,rows=8)
        np.testing.assert_array_equal(a,b);np.testing.assert_allclose(a,2)
    def test_edges_invalid_and_rgb_weights(self):
        d=np.array([[1.,4.,np.nan],[1.,4.,np.nan]],np.float32);lo=np.zeros((2,3,3),np.uint8);hi=np.zeros((6,9,3),np.uint8)
        a=upsample(d,lo,hi);np.testing.assert_allclose(a[:,:3],1);np.testing.assert_allclose(a[:,3:6],4);self.assertTrue(np.isnan(a[:,6:]).all())
        d=np.array([[1.,1.04]],np.float32);lo=np.array([[[0,0,0],[255,255,255]]],np.uint8);hi=np.zeros((2,4,3),np.uint8)
        self.assertLess(float(upsample(d,lo,hi)[0,1]),1.001)
    def test_camera_and_invalid_shape(self):
        self.assertEqual(native_camera(10,(4,6),(8,12)),20)
        with self.assertRaises(ValueError):native_camera(10,(4,6),(8,13))
    def test_native_resume_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'photo.png';lo=np.zeros((4,6,3),np.uint8);hi=np.zeros((8,12,3),np.uint8);hi[:,:,0]=np.arange(12)*20;Image.fromarray(hi).save(src)
            job=root/'previous';c=job/'cache';c.mkdir(parents=True)
            Image.fromarray(lo).save(c/'000000.png');Image.fromarray(hi).save(c/'000000.native.png');np.savez(c/'000000.npz',depth=np.full((4,6),2,np.float32),focallength_px=10)
            a=SimpleNamespace(input=str(src),start=0,end=None,step=1,focal=0.,model='l',precision='auto',temporal='buffered',window=16,overlap=4,max_mp=4.,lens_mode='corrected',distortion='0,0,0,0,0')
            (c/'depth_manifest.json').write_text(json.dumps(dict(signature=depth_signature(a),frames=[dict(name='000000',frame=0,timestamp=None,width=6,height=4,focal_px=10.)])))
            seal_depth(job)
            p=subprocess.run([sys.executable,str(Path(__file__).with_name('engine.py')),str(src),'--quality=direct','--max-mp=4','--sampling=surface-native','--point-budget=96','--formats=PLY,NPZ','--resume-depth',str(job)],capture_output=True,text=True,timeout=60)
            self.assertEqual(p.returncode,0,p.stderr);out=Path(next(s.split('=',1)[1] for s in p.stdout.splitlines() if s.startswith('SHARP2_RESULT=')))
            m=json.loads((out/'animation.json').read_text())['frames'][0];self.assertEqual(m['splat_grid']['width'],12);self.assertEqual(m['splat_grid']['focal_px'],20)
            v,_=read_vertices(out/'PLY'/'000000.ply');self.assertEqual(len(v),96);np.testing.assert_allclose(v['z'],2);self.assertGreater(np.ptp(v['f_dc_0']),1);del v
            with np.load(out/'NPZ'/'000000.npz') as data:self.assertEqual(data['depth'].shape,(4,6))

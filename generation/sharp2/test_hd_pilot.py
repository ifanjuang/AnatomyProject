import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from direct_gs import save
from ply_audit import audit,read_vertices,columns
from refine_direct import write_colors,load_reference,camera_for_resize,rgb_from_sh,sh_from_rgb

class HDPilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.job=Path(self.tmp.name);(self.job/'PLY').mkdir();(self.job/'cache').mkdir();self.p=self.job/'PLY'/'000000.ply'
        self.rgb=np.array([[80,90,100],[120,130,140]],np.uint8)
        save(self.p,np.array([[0,0,2],[1,0,2]],np.float32),self.rgb,np.full((2,3),.1,np.float32),np.array([[1,0,0,0]]*2,np.float32))
        Image.fromarray(np.tile(self.rgb[None],(2,1,1))).save(self.job/'cache'/'000000.png')
        (self.job/'animation.json').write_text(json.dumps({'sampling':'adaptive','frames':[{'name':'000000','width':2,'height':2,'focal_px':20}]}))
    def tearDown(self):self.tmp.cleanup()
    def test_valid_ply(self):
        a=audit(self.p);self.assertEqual(a['status'],'passed');self.assertEqual(a['vertices'],2);self.assertTrue(a['exact_length_checked'])
    def test_truncation(self):
        self.p.write_bytes(self.p.read_bytes()[:-1]);self.assertRaisesRegex(ValueError,'byte length',audit,self.p)
    def test_nan_and_bad_quat(self):
        v,_=read_vertices(self.p);offset=v.offset;dtype=v.dtype;del v
        a=np.memmap(self.p,mode='r+',dtype=dtype,offset=offset,shape=(2,));a['x'][0]=np.nan;a['rot_0'][1]=0;a.flush();del a
        r=audit(self.p);self.assertEqual(r['status'],'invalid');self.assertEqual(r['nonfinite'],1);self.assertEqual(r['bad_quaternion'],1)
    def test_extra_elements(self):
        raw=self.p.read_bytes();self.p.write_bytes(raw.replace(b'end_header\n',b'element intrinsic 1\nproperty float focal\nend_header\n')+np.array([20],'<f4').tobytes())
        a=audit(self.p);self.assertEqual(a['elements'],['vertex','intrinsic']);self.assertEqual(a['status'],'passed')
    def test_colors_only(self):
        original=self.p.read_bytes();dest=self.job/'new.ply';rgb=np.array([[.2,.4,.6],[.8,.5,.1]],np.float32);write_colors(self.p,dest,rgb)
        a,_=read_vertices(self.p);b,_=read_vertices(dest)
        for n in a.dtype.names:
            if not n.startswith('f_dc_'):np.testing.assert_array_equal(a[n],b[n])
        np.testing.assert_allclose(rgb_from_sh(columns(b,('f_dc_0','f_dc_1','f_dc_2'))),rgb,atol=1e-6);self.assertEqual(self.p.read_bytes(),original)
        self.assertRaises(ValueError,write_colors,self.p,self.p,rgb);self.assertRaises(ValueError,write_colors,self.p,dest,rgb)
        del a,b
    def test_reference_and_camera(self):
        p,v,rgb,f=load_reference(self.job,'000000');self.assertEqual(p,self.p);self.assertEqual(f,20);self.assertEqual(rgb.shape,(2,2,3));del v
        np.testing.assert_allclose(camera_for_resize(100,100,60,50,30),[[50,0,25],[0,50,15],[0,0,1]])
        np.testing.assert_allclose(rgb_from_sh(sh_from_rgb(np.array([0.,.5,1.]))),[0,.5,1])
    def test_surface_reference(self):
        (self.job/'animation.json').write_text(json.dumps({'sampling':'surface','frames':[{'name':'000000','width':2,'height':2,'focal_px':20}]}))
        p,v,rgb,f=load_reference(self.job,'000000');self.assertEqual(p,self.p);del v
    def test_reject_non_direct(self):
        (self.job/'animation.json').write_text('{"sampling": null}');self.assertRaisesRegex(ValueError,'Direct GS',load_reference,self.job,'000000')

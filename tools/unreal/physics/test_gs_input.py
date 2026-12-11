import unittest
from types import SimpleNamespace
import numpy as np
import torch
from gs_input import native, decode_elements

class InputTests(unittest.TestCase):
    def setUp(self):
        self.K=np.array([[80.,0,12.25],[0,90.,13.75],[0,0,1.]])
        self.hw=(40,60)
        names=['x','y','z','opacity']+[f'scale_{i}' for i in range(3)]+[f'rot_{i}' for i in range(4)]
        v=np.zeros(2,dtype=[(k,'<f4') for k in names]); v['x']=[2,1]; v['z']=3; v['opacity']=[0,np.inf]; v['rot_0']=2
        for i in range(3): v[f'scale_{i}']=np.log(.2*(i+1))
        def block(name,a):
            b=np.zeros(len(a),dtype=[(name,'<f4')]); b[name]=a; return b
        self.e={'vertex':v,'intrinsic':block('intrinsic',self.K.ravel()),'image_size':block('image_size',[60,40]),'extrinsic':block('extrinsic',np.eye(4).ravel()),'frame':block('frame',[1,2])}
    def decode(self,**kw): return decode_elements(self.e,camera_local_meters=True,**kw)
    def test_order_and_activations(self):
        a=self.decode(); np.testing.assert_array_equal(a.means[:,0],[2,1]); np.testing.assert_allclose(a.scales,[[.2,.4,.6]]*2,rtol=1e-6); np.testing.assert_array_equal(a.opacities,[.5,1]); np.testing.assert_array_equal(a.quats,[[1,0,0,0]]*2)
    def test_intrinsics(self):
        a=self.decode(); np.testing.assert_allclose(a.K,self.K); self.assertEqual(a.source_hw,self.hw)
    def test_no_defaults(self):
        del self.e['intrinsic']; del self.e['image_size']
        with self.assertRaises(ValueError): self.decode()
        self.assertEqual(self.decode(K=self.K,source_hw=self.hw).source_hw,self.hw)
    def test_conflict(self):
        with self.assertRaises(ValueError): self.decode(K=np.eye(3))
        with self.assertRaises(ValueError): self.decode(source_hw=(60,40))
    def test_extrinsic(self):
        self.e['extrinsic']['extrinsic'][3]=1
        with self.assertRaises(ValueError): self.decode()
    def test_frame(self):
        self.e['frame']['frame'][0]=2
        with self.assertRaises(ValueError): self.decode()
    def test_convention(self):
        with self.assertRaises(ValueError): decode_elements(self.e)
    def test_bad_values(self):
        self.e['vertex']['scale_0'][0]=np.inf
        with self.assertRaises(ValueError): self.decode()
    def test_native(self):
        a=self.decode(); g=SimpleNamespace(mean_vectors=a.means[None],quaternions=a.quats[None],singular_values=a.scales[None],opacities=a.opacities[None]); b=native(g,self.K,self.hw)
        np.testing.assert_array_equal(a.scales,b.scales); np.testing.assert_array_equal(a.opacities,b.opacities)
    def test_bad_camera(self):
        del self.e['intrinsic']; del self.e['image_size']; K=self.K.copy(); K[0,1]=.5
        with self.assertRaises(ValueError): self.decode(K=K,source_hw=self.hw)

import unittest
import numpy as np
from scipy.spatial.transform import Rotation
from direct_gs import initialize
from surface_footprint import footprints


def rotation(q):return Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()

def cov(s,q):
    r=rotation(q);return (r*s[:,None,:]**2)@r.transpose(0,2,1)

class SurfaceTests(unittest.TestCase):
    def test_frontal_plane_covariance(self):
        d=np.full((50,60),2.,np.float32); x=np.array([25]); y=np.array([25]); w=np.array([4.]); h=np.array([2.])
        s,q=footprints(d,d>0,x,y,w,h,100.)
        np.testing.assert_allclose(cov(s,q)[0],np.diag([(.65*4*.02)**2,(.65*2*.02)**2,(.15*.65*2*.02)**2]),rtol=1e-5,atol=1e-9)
    def test_slanted_plane(self):
        h,w=65,81; f=120.; y,x=np.indices((h,w)); rayx=(x-(w-1)/2)/f; rayy=(y-(h-1)/2)/f
        n=np.array([.5,-.35,1.]); n/=np.linalg.norm(n); d=(2/(n[0]*rayx+n[1]*rayy+n[2])).astype(np.float32)
        s,q=footprints(d,d>0,np.array([40,30,50]),np.array([32,23,41]),np.array([3,5,4]),np.array([4,3,2]),f)
        r=rotation(q); self.assertTrue(np.all(np.abs(r[:,:,2]@n)>.99999));self.assertTrue(np.all(s[:,2]<s[:,1]));np.testing.assert_allclose(np.linalg.det(r),1,atol=1e-6)
    def test_depth_edge_and_invalid(self):
        d=np.ones((40,60),np.float32)*2; d[:,30:]=8.; valid=d>0; valid[17,20]=False
        x=np.array([29,15,20]); y=np.array([20,20,18]); w=np.full(3,8.); h=w.copy()
        s,q=footprints(d,valid,x,y,w,h,100.); c=cov(s,q)
        self.assertLess(c[0,0,0],c[1,0,0]/20);self.assertLess(c[2,1,1],c[1,1,1]/20)
    def test_same_centres_and_budget(self):
        rng=np.random.default_rng(42);d=np.ones((100,120),np.float32)*2;d[:,60:]=4;d[10:20,10:20]=np.nan;rgb=rng.integers(0,256,d.shape+(3,),dtype=np.uint8)
        a=initialize(d,rgb,120,1000,sampling='adaptive');b=initialize(d,rgb,120,1000,sampling='surface')
        np.testing.assert_array_equal(a[0],b[0]);np.testing.assert_array_equal(a[1],b[1]);self.assertLessEqual(len(b[0]),1000);self.assertTrue(np.all(np.isfinite(b[2])) and np.all(b[2]>0));np.testing.assert_allclose(np.linalg.norm(b[3],axis=1),1,atol=1e-6)
    def test_empty_and_thin_surface(self):
        d=np.full((15,18),np.nan,np.float32);rgb=np.zeros(d.shape+(3,),np.uint8)
        p,*_=initialize(d,rgb,100,100,sampling='surface');self.assertEqual(len(p),0)
        d[:,3]=2; p,c,s,q=initialize(d,rgb,100,30,sampling='surface');self.assertGreater(len(p),0);self.assertTrue(np.all(s>0));self.assertTrue(np.isfinite(q).all())
    def test_batch_invariance(self):
        d=np.ones((20,30),np.float32);x=np.array([1,4,10,15]);y=np.array([2,4,10,15]);w=np.ones(4)*3
        a=footprints(d,d>0,x,y,w,w,100,batch=1);b=footprints(d,d>0,x,y,w,w,100,batch=10)
        for i,j in zip(a,b):np.testing.assert_allclose(i,j,atol=1e-7)
    def test_grazing_angle_footprint_bounded(self):
        d=np.tile(np.linspace(1.,1.5,20,dtype=np.float32),(20,1));x=np.array([10]);y=np.array([10]);w=np.ones(1)
        s,q=footprints(d,d>0,x,y,w,w,4000.)
        self.assertLessEqual(s[0,0],4*.65*d[10,10]/4000+1e-8)
        np.testing.assert_allclose(np.linalg.norm(q,axis=1),1,atol=1e-6)

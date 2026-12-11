import numpy as np
from human_refinement import ray_factors,normal_confidence
from human_depth import fuse

def test_ray_order_and_projection():
    z=np.linspace(.5,4,10000); p=np.stack((z*.02,z*.01,z),1); d=np.ones((40,40))*2
    for target in (d*.7,d*1.3,d):
        f=ray_factors(p,d,target,100,1); q=p*f[:,None]
        assert np.all(np.diff(q[:,2])>0)
        np.testing.assert_allclose(q[:,:2]/q[:,2,None],p[:,:2]/p[:,2,None])
        assert abs(f[-1]-1)<.001
    np.testing.assert_array_equal(ray_factors(p,d,d,100),1)

def test_normal_gate():
    d=np.ones((40,40))*2; n=np.zeros((40,40,3)); n[...,2]=1
    assert normal_confidence(d,n,100).min()>.99
    n[...,2]=0; n[...,0]=1
    assert normal_confidence(d,n,100).max()<.001
    h=d.copy(); h[10:20,10:20]=2.4
    o,_=fuse(d,h,np.ones_like(d),confidence_map=np.zeros_like(d)); np.testing.assert_array_equal(o,d)

def test_invalid_support():
    d=np.ones((40,40))*2; t=d.copy(); t[19:22,19:22]=np.nan
    np.testing.assert_array_equal(ray_factors(np.array([[0,0,2],[100,0,2],[0,0,-1]]),d,t,100),1)

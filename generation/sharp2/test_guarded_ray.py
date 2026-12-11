import numpy as np
from guarded_ray import GuardedRay
from human_refinement import ray_factors

def test_flat_and_order():
    d=np.full((64,64),2.); z=np.linspace(.5,4,10000); p=np.stack((z*.02,z*.01,z),1)
    for t in (d*.7,d*1.3,d):
        w=GuardedRay(d,t,100); f=w.factors(p,1,chunk=37)
        np.testing.assert_allclose(f,ray_factors(p,d,t,100,1),rtol=2e-7)
        assert np.all(np.diff(z*f)>0)
        np.testing.assert_array_equal(f,w.factors(p,1))

def test_edges_and_holes():
    d=np.ones((65,65)); d[:,33:]=2; t=d*1.1; t[15,15]=np.nan
    w=GuardedRay(d,t,100)
    p=np.array([[0,0,1],[-.15,0,1],[-.17,-.17,1],[0,0,-1],[np.nan,0,1]])
    f=w.factors(p); assert f[0]==f[2]==f[3]==f[4]==1; assert f[1]>1

def test_target_only_edge():
    d=np.ones((65,65)); t=d*1.1; t[:,33:]=2
    assert GuardedRay(d,t,100).factors([[0,0,1]])[0]==1

import numpy as np
from covariance_transport import transport
from human_refinement import ray_factors

def test_identity():
    p=np.array([[.1,.2,2.]]) ; c=np.array([np.diag([.01,.02,.03])]); d=np.ones((64,64))*2
    q,v,r=transport(p,c,d,d,100)
    np.testing.assert_array_equal(q,p); np.testing.assert_array_equal(v,c)

def test_projected_covariance():
    p=np.array([[.1,.2,2.],[.05,.1,2.2]]); c=np.repeat(np.diag([.01,.02,.03])[None],2,0); d=np.ones((64,64))*2
    q,v,r=transport(p,c,d,d*1.1,100)
    def project(x,s):
        j=np.zeros((len(x),2,3)); j[:,0,0]=j[:,1,1]=100/x[:,2]; j[:,:,2]=-100*x[:,:2]/x[:,2,None]**2
        return j@s@j.transpose(0,2,1)
    np.testing.assert_allclose(project(q,v),project(p,c),rtol=1e-10,atol=1e-10)
    assert np.all(np.linalg.eigvalsh(v)>0)
    assert not np.allclose(v,c*ray_factors(p,d,d*1.1,100)[:,None,None]**2)

def test_discontinuity_guard():
    p=np.array([[0.,0.,2.]]); c=np.eye(3)[None]*.01; d=np.ones((64,64))*2; t=d.copy(); t[:,32:]=np.nan
    q,v,r=transport(p,c,d,t,100)
    assert np.isfinite(v).all(); assert np.all(np.linalg.eigvalsh(v)>0)

def test_chunks():
    p=np.array([[0.,0.,2.],[.1,.1,2.1]]); c=np.repeat(np.eye(3)[None],2,0); d=np.ones((64,64))*2
    a=transport(p,c,d,d*1.1,100,chunk=1); b=transport(p,c,d,d*1.1,100,chunk=20)
    np.testing.assert_array_equal(a[1],b[1]); assert a[2]==b[2]

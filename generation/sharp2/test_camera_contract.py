import numpy as np
import pytest
from camera_contract import intrinsics,resize_crop,projection_jacobian
from human_refinement import ray_factors,normal_confidence
from covariance_transport import transport

K=np.array([[100.,5,21],[0,150,12],[0,0,1]])

def test_legacy():
    d=np.ones((40,60))*2; p=np.array([[.1,.2,2.]])
    np.testing.assert_array_equal(ray_factors(p,d,d*1.1,100),ray_factors(p,d,d*1.1,intrinsics(100,d.shape)))

def test_offcenter():
    d=np.ones((40,60))*2; t=d.copy(); t[11:14,20:23]*=1.1
    p=np.array([[0.,0.,2.]])
    assert ray_factors(p,d,t,K)[0]>1
    q,c,_=transport(p,np.eye(3)[None]*.001,d,t,K)
    np.testing.assert_allclose(q[:,:2]/q[:,2,None],p[:,:2]/p[:,2,None])
    j=projection_jacobian(q,K); j0=projection_jacobian(p,K)
    np.testing.assert_allclose(j@c@j.transpose(0,2,1),j0@(np.eye(3)[None]*.001)@j0.transpose(0,2,1),rtol=1e-10)

def test_resize_crop():
    k=resize_crop(K,2,.5,3,4); p=np.array([.2,.1,1.]); uv=K@p
    np.testing.assert_allclose((k@p)[:2],(uv[:2]-[3,4]+.5)*[2,.5]-.5)

def test_normals():
    d=np.ones((40,60))*2; n=np.zeros((40,60,3)); n[...,2]=1
    assert normal_confidence(d,n,K).min()>.99

@pytest.mark.parametrize('bad',[None,0,np.nan,np.eye(2),[[1,0,0],[1,1,0],[0,0,1]]])
def test_invalid(bad):
    with pytest.raises(ValueError): intrinsics(bad,(40,60))

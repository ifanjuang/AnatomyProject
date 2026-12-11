import numpy as np
import pytest
from canonical_uv_reference import evaluate


def fixture():
    p=np.array([[[0.,0,0],[2,0,0],[0,4,0]]]);uv=np.array([[[0.,0],[1,0],[0,1]]]);b=np.array([[.25,.25,.5]]);t=np.array([[[1.,0],[0,1],[0,0]]]);return p,uv,b,t


def test_exact_affine():
    p,u,b,t=fixture();r=evaluate(p,u,b,t)
    np.testing.assert_allclose(r['point'],[[.5,2,0]])
    np.testing.assert_allclose(r['uv'],[[.25,.5]])
    np.testing.assert_allclose(r['jacobian'],[[[.5,0],[0,.25]]])
    assert r['handedness'][0]==1


def test_seam_preserved_and_mirror():
    p,u,b,t=fixture();u2=u.copy();u2[:,:,0]=2-u2[:,:,0]
    r=evaluate(np.repeat(p,2,0),np.concatenate((u,u2)),np.repeat(b,2,0),np.repeat(t,2,0))
    np.testing.assert_allclose(r['uv'],[[.25,.5],[1.75,.5]])
    assert r['handedness'].tolist()==[1,-1]


def test_rigid_pose():
    p,u,b,t=fixture();a=np.array([[0,0,1],[1,0,0],[0,1,0.]])
    r=evaluate(p@a.T+10,u,b,a@t)
    np.testing.assert_allclose(r['jacobian'],evaluate(p,u,b,t)['jacobian'])


@pytest.mark.parametrize('bad',['geometry','uv','bary','tangent'])
def test_reject(bad):
    p,u,b,t=fixture()
    if bad=='geometry':p[:,2]=p[:,1]
    if bad=='uv':u[:,2]=u[:,1]
    if bad=='bary':b[0]=[1.1,-.1,0]
    if bad=='tangent':t[0,2,0]=1
    with pytest.raises(ValueError):evaluate(p,u,b,t)

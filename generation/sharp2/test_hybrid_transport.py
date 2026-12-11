import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from guarded_ray import GuardedRay
from hybrid_transport import transport


def data():
    p=np.array([[.01,.01,2.],[.05,.05,2.05],[.05,.05,2.1]])
    s=np.array([[.01,.01,.01],[.01,.02,.08],[.02,.04,.16]])
    q=np.tile([1.,0,0,0],(3,1))
    return p,s,q


def cov(s,q):
    root=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()*s[:,None,:]
    return root@root.transpose(0,2,1)


def test_modes_and_chunk_invariance():
    d=np.full((128,128),2.); w=GuardedRay(d,d*1.1,128); p,s,q=data()
    a=transport(w,p,s,q); b=transport(w,p,s,q,chunk=1)
    assert a[3]['status'].tolist()==[1,2,3]
    np.testing.assert_allclose(a[0],b[0]);np.testing.assert_allclose(cov(*a[1:3]),cov(*b[1:3]))
    for x,y in zip(a[:3],(p,s,q)):np.testing.assert_array_equal(x[2],y[2])
    assert (np.linalg.eigvalsh(cov(*a[1:3]))>0).all()


def test_identity_and_invalid():
    d=np.ones((32,32));p,s,q=data();p[1,2]=-1;q[2]*=2
    a=transport(GuardedRay(d,d,32),p,s,q)
    assert a[3]['status'].tolist()==[0,4,4]
    for x,y in zip(a[:3],(p,s,q)):np.testing.assert_array_equal(x,y)


def test_affine_exact():
    class Uniform:
        def differential(self,x,strength):return np.full(len(x),1.1),np.zeros_like(x),np.ones(len(x),bool)
    p,s,q=data();q[0]=[np.sqrt(.5),np.sqrt(.5),0,0]
    a=transport(Uniform(),p,s,q)
    assert a[3]['status'].tolist()==[1,1,1]
    np.testing.assert_allclose(a[0],p*1.1)
    np.testing.assert_allclose(cov(*a[1:3]),cov(s,q)*1.21,atol=1e-14)


def test_sigma_moments_against_gauss_hermite():
    from numpy.polynomial.hermite import hermgauss
    import itertools
    d=np.full((128,128),2.);w=GuardedRay(d,d*1.1,128);p,s,q=data();p=p[1:2];s=s[1:2];q=q[1:2]
    a=transport(w,p,s,q);assert a[3]['status'][0]==2
    v,weights=hermgauss(12);nodes=np.array(list(itertools.product(v,repeat=3)))*np.sqrt(2)
    weights=np.prod(np.array(list(itertools.product(weights,repeat=3))),axis=1)/np.pi**1.5
    samples=p+nodes*s; mapped=samples*w.differential(samples)[0][:,None]
    center=weights@mapped; diff=mapped-center; truth=(diff*weights[:,None]).T@diff
    np.testing.assert_allclose(a[0][0],center,atol=3e-4)
    assert np.linalg.norm(cov(*a[1:3])[0]-truth)/np.linalg.norm(truth)<.025


def test_scale_equivariance():
    d=np.full((128,128),2.);p,s,q=data();a=transport(GuardedRay(d,d*1.1,128),p,s,q)
    b=transport(GuardedRay(d*10,d*11,128),p*10,s*10,q)
    np.testing.assert_array_equal(a[3]['status'],b[3]['status'])
    np.testing.assert_allclose(a[0],b[0]/10,rtol=1e-6)
    np.testing.assert_allclose(cov(*a[1:3]),cov(*b[1:3])/100,rtol=1e-5,atol=1e-9)

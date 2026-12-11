import numpy as np
from scipy.spatial.transform import Rotation
from guarded_ray import GuardedRay
from guarded_transport import transport
from camera_contract import projection_jacobian

def cov(s,q):
    r=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix(); a=r*s[:,None,:]; return a@a.transpose(0,2,1)

def test_projection_and_chunks():
    d=np.full((64,64),2.); p=np.array([[.1,.2,2.1],[.05,.1,2.2]]); s=np.array([[.1,.2,.3],[.03,.04,.05]]); q=np.tile([1.,0,0,0],(2,1)); w=GuardedRay(d,d*1.1,100)
    a=transport(w,p,s,q); b=transport(w,p,s,q,chunk=1)
    for x,y in zip(a[:3],b[:3]): np.testing.assert_allclose(x,y)
    np.testing.assert_allclose(a[0],p*w.factors(p)[:,None]); j=projection_jacobian(p,w.k); k=projection_jacobian(a[0],w.k)
    np.testing.assert_allclose(j@cov(s,q)@j.transpose(0,2,1),k@cov(a[1],a[2])@k.transpose(0,2,1),rtol=1e-10,atol=1e-10)
    assert a[3]['changed']==2

def test_identity_and_invalid():
    d=np.ones((32,32)); p=np.array([[0.,0.,1.],[0,0,-1]]); s=np.ones_like(p); q=np.tile([1.,0,0,0],(2,1)); a=transport(GuardedRay(d,d,100),p,s,q)
    for x,y in zip(a[:3],(p,s,q)): np.testing.assert_array_equal(x,y)
    assert a[3]['invalid_unchanged']==1

def test_fallback():
    d=np.ones((64,64)); p=np.array([[.01,.01,1.1]]); s=np.array([[.1,.2,.3]]); q=np.array([[1.,0,0,0]]); w=GuardedRay(d,d*1.1,100); a=transport(w,p,s,q,max_condition=1.)
    assert a[3]['similarity_fallback']==1
    np.testing.assert_allclose(a[1],s*w.factors(p)[:,None]); np.testing.assert_array_equal(a[2],q)

def test_analytic_gradient_skew():
    y,x=np.mgrid[:64,:64]; d=2+.002*x+.003*y; t=d*(1+.001*(x-20)); k=np.array([[100,4,31.5],[0,110,31.5],[0,0,1.]])
    w=GuardedRay(d,t,k); p=np.array([[.023,.047,2.1],[-.07,.031,2.2]])
    f,g,ok=w.differential(p); assert ok.all()
    for i in range(3):
        h=np.eye(3)[i]*1e-6
        fd=(np.log(w.differential(p+h)[0])-np.log(w.differential(p-h)[0]))/2e-6
        np.testing.assert_allclose(g[:,i],fd,rtol=1e-5,atol=1e-8)

def test_zero_displacement_nonzero_derivative():
    d=np.ones((64,64)); t=d.copy(); t[:,31]=.9375; t[:,32]=1.0625
    w=GuardedRay(d,t,100,jump=.2); p=np.array([[0.,.003,1.]])
    f,g,ok=w.differential(p); assert f[0]==1 and ok[0] and g[0,0]!=0
    s=np.array([[.1,.2,.3]]); q=np.array([[1.,0,0,0]])
    a=transport(w,p,s,q,max_condition=100)
    np.testing.assert_array_equal(a[0],p); assert not np.allclose(cov(a[1],a[2]),cov(s,q))

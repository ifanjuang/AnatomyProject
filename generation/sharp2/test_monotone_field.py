import numpy as np
from guarded_ray import GuardedRay
from linearization import inspect

def test_bounds():
    d=np.ones((32,32)); z=np.exp(np.linspace(-2,2,2000)); p=np.stack((z*.01,z*.02,z),1)
    for t in (d*.5,d*2):
        w=GuardedRay(d,t,100,axial_strain=.2); f,g,_=w.differential(p,1)
        derivative=1+(p*g).sum(1); lo,hi=w.axial_bounds(1)
        assert lo>=.8-1e-12 and hi<=1.2+1e-12
        assert np.all((derivative>=lo-1e-12)&(derivative<=hi+1e-12))
        assert np.all(np.diff(z*f)>0)

def test_linearization():
    d=np.ones((64,64)); p=np.array([[.003,.004,1.],[.003,.004,1.1]]); s=np.full_like(p,.03); q=np.tile([1.,0,0,0],(2,1))
    np.testing.assert_allclose(inspect(GuardedRay(d,d,100),p,s,q),0,atol=1e-15)
    w=GuardedRay(d,d*1.1,100); a=inspect(w,p,s,q); assert np.all(a[:,2]>0)
    np.testing.assert_allclose(a,inspect(w,p,s,q,chunk=1))

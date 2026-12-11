import unittest
import numpy as np
from plane_moments import compile_plane, transport_plane, face_risks, sigma_points, sample_moments

class PlaneTests(unittest.TestCase):
    def setUp(self):
        self.s=np.array([[.4,.15,.02],[.15,.8,.1],[.02,.1,.3]])
        self.n=np.array([1.,2.,-1.])/np.sqrt(6)
        self.o=np.array([1.,2.,3.]); self.y=np.array([2.,-1.,4.])
        self.a=np.array([[1.,.2,0],[0,.8,.1],[0,0,1.1]])
        self.b=self.a+np.outer([.1,-.3,.25],self.n)
    def test_quadrature_reference(self):
        # Independent conditional 1D Gaussian integration, split at the kink.
        for z in (-8.,-3.,-1.,0.,1.,3.,8.):
            sig=np.sqrt(self.n@self.s@self.n)
            p=self.o+z*sig*self.n
            m,c=transport_plane(compile_plane(p,self.s,self.o,self.n),self.a,self.b,self.y)
            w,v=np.polynomial.legendre.leggauss(80)
            means=[]; second=[]; mass=0.
            k=self.s@self.n/sig
            residual=self.s-np.outer(k,k)
            for lo,hi,a in ((-12.,-z,self.a),(-z,12.,self.b)):
                x=(hi+lo)/2+(hi-lo)/2*w
                weights=v*(hi-lo)/2*np.exp(-x*x/2)/np.sqrt(2*np.pi)
                q=self.y+(p-self.o+x[:,None]*k)@a.T
                means.append(weights@q)
                second.append(q.T@(q*weights[:,None])+weights.sum()*a@residual@a.T)
                mass+=weights.sum()
            ref=sum(means)/mass
            cov=sum(second)/mass-np.outer(ref,ref)
            np.testing.assert_allclose(m,ref,rtol=1e-10,atol=1e-11)
            np.testing.assert_allclose(c,cov,rtol=1e-10,atol=1e-11)
    def test_affine(self):
        p=self.o+.3*self.n
        m,c=transport_plane(compile_plane(p,self.s,self.o,self.n),self.a,self.a,self.y)
        np.testing.assert_allclose(m,self.y+self.a@(p-self.o)); np.testing.assert_allclose(c,self.a@self.s@self.a.T)
    def test_rigid(self):
        r=np.array([[0.,-1,0],[1,0,0],[0,0,1]])
        p=self.o-self.n
        m,c=transport_plane(compile_plane(p,self.s,self.o,self.n),r,r,self.y)
        np.testing.assert_allclose(m,self.y+r@(p-self.o)); np.testing.assert_allclose(c,r@self.s@r.T)
    def test_reversed_plane(self):
        p=self.o+.4*self.n
        m,c=transport_plane(compile_plane(p,self.s,self.o,self.n),self.a,self.b,self.y)
        q,t=transport_plane(compile_plane(p,self.s,self.o,-self.n),self.b,self.a,self.y)
        np.testing.assert_allclose(m,q); np.testing.assert_allclose(c,t)
    def test_discontinuous(self):
        b=compile_plane(self.o,self.s,self.o,self.n)
        with self.assertRaises(ValueError): transport_plane(b,np.eye(3),2*np.eye(3),self.y)
        with self.assertRaises(ValueError): transport_plane(b,np.eye(3),-np.eye(3),self.y)
    def test_risks(self):
        p=np.array([0.,0.,3.]); s=np.eye(3)
        risks=face_risks(p,s,[[0,0,0],[0,0,0]],[[0,0,1],[1,0,0]])
        np.testing.assert_allclose(risks,[.00134989803163,.5])
    def test_sigma(self):
        for count in (4,6):
            p=self.o+.2*self.n; q=sigma_points(p,self.s,count)
            m,c=sample_moments(q@self.a.T+self.y)
            np.testing.assert_allclose(m,self.a@p+self.y); np.testing.assert_allclose(c,self.a@self.s@self.a.T)
    def test_bad_inputs(self):
        with self.assertRaises(ValueError): compile_plane(self.o,-self.s,self.o,self.n)
        with self.assertRaises(ValueError): compile_plane(self.o,self.s,self.o,[0,0,0])
    def test_far_tail(self):
        for d in (-100.,100.):
            p=self.o+d*self.n; a=self.a if d<0 else self.b
            m,c=transport_plane(compile_plane(p,self.s,self.o,self.n),self.a,self.b,self.y)
            np.testing.assert_allclose(m,self.y+a@(p-self.o)); np.testing.assert_allclose(c,a@self.s@a.T)

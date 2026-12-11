"""CPU check of shader algebra, not GPU execution or C++ build."""
import unittest
import numpy as np

A = np.array([[0,0,1],[1,0,0],[0,-1,0]],dtype=np.float64)


def shader_formula(F,O,C,R,t,s,dtype=np.float32):
    a=A.astype(dtype)
    F,O,C,R,t=(np.asarray(x,dtype=dtype) for x in (F,O,C,R,t))
    I=np.eye(3,dtype=dtype)
    D=F-I
    M=a@R.T
    J=I+M@D@R@a.T
    b=(dtype(100)/dtype(s))*(M@((C-O)+D@(t-O)))
    return J,b


def direct(p,F,O,C,R,t,s):
    camera=A.T@p/100
    locked=s*(R@camera)+t
    deformed=C+F@(locked-O)
    return 100*A@(R.T@(deformed-t))/s


class FaceMathTests(unittest.TestCase):
    def test_rest_exact(self):
        R=np.array([[0,-1,0],[1,0,0],[0,0,1.]])
        O=np.array([1.,2.,3.])
        J,b=shader_formula(np.eye(3),O,O,R,[.1,.2,.3],2.)
        np.testing.assert_array_equal(J,np.eye(3))
        np.testing.assert_array_equal(b,np.zeros(3))

    def test_translation(self):
        R=np.array([[0,-1,0],[1,0,0],[0,0,1.]])
        J,b=shader_formula(np.eye(3),[1,2,3],[1.2,2,3],R,[.1,.2,.3],2.)
        np.testing.assert_allclose(b,[0,0,10],atol=1e-4)
        np.testing.assert_array_equal(J,np.eye(3))

    def test_random_equivalence(self):
        rng=np.random.default_rng(20261205)
        for _ in range(256):
            R,_=np.linalg.qr(rng.normal(size=(3,3)))
            if np.linalg.det(R)<0: R[:,0]*=-1
            F=np.eye(3)+rng.normal(scale=.25,size=(3,3))
            if np.linalg.det(F)<=0: continue
            O=rng.uniform(-3,3,3); C=O+rng.normal(scale=.15,size=3)
            t=rng.normal(scale=.1,size=3); s=rng.uniform(.25,4)
            p=rng.uniform(-400,400,3)
            J,b=shader_formula(F,O,C,R,t,s)
            expected=direct(p,F,O,C,R,t,s)
            np.testing.assert_allclose(J@p+b,expected,rtol=0,atol=.001)
            # Derivative from independent evaluations on three UE basis offsets.
            ref=np.column_stack([direct(p+e,F,O,C,R,t,s)-expected for e in np.eye(3)])
            cov=rng.normal(size=(3,3)); cov=cov@cov.T
            np.testing.assert_allclose(J@cov@J.T,ref@cov@ref.T,rtol=1e-5,atol=1e-5)

    def test_conservative_stretch(self):
        rng=np.random.default_rng(17)
        for _ in range(256):
            J=rng.normal(size=(3,3))
            bound=np.sqrt(np.linalg.norm(J,1)*np.linalg.norm(J,np.inf))
            self.assertGreaterEqual(bound+1e-12,np.linalg.svd(J,compute_uv=False)[0])
        self.assertEqual(np.sqrt(np.linalg.norm(np.eye(3),1)*np.linalg.norm(np.eye(3),np.inf)),1.)

if __name__=='__main__': unittest.main()

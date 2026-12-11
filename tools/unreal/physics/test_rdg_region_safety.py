"""CPU model of the RDG safety policy; not HLSL execution."""
import unittest
import numpy as np


def norm_upper(F):
    a=np.abs(F)
    return np.sqrt(np.max(np.sum(a,axis=0))*np.max(np.sum(a,axis=1)))


def admit(F):
    F=np.asarray(F,dtype=np.float32)
    if not np.isfinite(F).all(): return False
    det=np.linalg.det(F)
    if not np.isfinite(det) or det<=1e-6 or norm_upper(F)>19.999: return False
    cof=np.stack((np.cross(F[1],F[2]),np.cross(F[2],F[0]),np.cross(F[0],F[1])))
    u=norm_upper(cof.T/det)
    return bool(np.isfinite(u) and u<=19.999)


def resolve(candidate, valid, region, previous=None):
    """Reference group transaction. State 0=rest, 1=fresh, >=2=held."""
    candidate=np.asarray(candidate)
    valid=np.asarray(valid,dtype=bool); region=np.asarray(region)
    out=np.tile(np.eye(3,4),(len(region),1,1))
    state=np.zeros(len(region),dtype=np.uint32)
    for r in np.unique(region):
        selected=region==r
        if valid[selected].all():
            out[selected]=candidate[selected]; state[selected]=1
        elif previous is not None:
            rows,old=previous
            use=selected & (old>0)
            out[use]=rows[use]
            state[use]=np.minimum(old[use].astype(np.uint64)+1,2**32-1)
    return out,state


class SafetyTests(unittest.TestCase):
    def test_determinant_alone_insufficient(self):
        F=np.diag([100.,.01,1.])
        self.assertAlmostEqual(np.linalg.det(F),1.)
        self.assertFalse(admit(F))
        self.assertFalse(admit(np.diag([-1.,1.,1.])))
        self.assertFalse(admit(np.diag([1.,0.,1.])))
        self.assertFalse(admit(np.diag([1.,np.nan,1.])))
        self.assertFalse(admit(np.diag([1.,.049,1.])))
        self.assertFalse(admit(np.diag([20.01,1.,1.])))
        self.assertTrue(admit(np.eye(3)))

    def test_random_certificate_against_svd(self):
        rng=np.random.default_rng(42)
        accepted=0
        for _ in range(1024):
            q,_=np.linalg.qr(rng.normal(size=(3,3)))
            r,_=np.linalg.qr(rng.normal(size=(3,3)))
            F=q@np.diag(np.exp(rng.uniform(-4,4,3)))@r.T
            if admit(F):
                sigma=np.linalg.svd(F.astype(np.float32).astype(float),compute_uv=False)
                self.assertGreaterEqual(sigma.min(),.05)
                self.assertLessEqual(sigma.max(),20.)
                accepted+=1
        self.assertGreater(accepted,100)

    def test_rigid_rotations(self):
        rng=np.random.default_rng(3)
        for _ in range(128):
            q,_=np.linalg.qr(rng.normal(size=(3,3)))
            if np.linalg.det(q)<0: q[:,0]*=-1
            self.assertTrue(admit(q))

    def test_region_transaction_and_recovery(self):
        region=[0,1,1,2]
        c=np.tile(np.eye(3,4),(4,1,1)); c[:,0,3]=[1,2,3,4]
        first=resolve(c,[True,True,True,False],region)
        np.testing.assert_array_equal(first[1],[1,1,1,0])
        c2=c.copy(); c2[:,0,3]+=10
        second=resolve(c2,[True,True,False,False],region,first)
        np.testing.assert_array_equal(second[1],[1,2,2,0])
        np.testing.assert_array_equal(second[0][1:3],first[0][1:3])
        self.assertEqual(second[0][0,0,3],11)
        third=resolve(c2,[True,True,False,False],region,second)
        np.testing.assert_array_equal(third[1],[1,3,3,0])
        fourth=resolve(c2,[True]*4,region,third)
        np.testing.assert_array_equal(fourth[0],c2)
        np.testing.assert_array_equal(fourth[1],[1]*4)

    def test_first_frame_and_saturation(self):
        c=np.tile(np.eye(3,4),(2,1,1)); c[:,0,3]=3
        out,state=resolve(c,[True,False],[0,0])
        np.testing.assert_array_equal(out,np.tile(np.eye(3,4),(2,1,1)))
        np.testing.assert_array_equal(state,[0,0])
        previous=(c,np.array([2**32-1,2**32-1],dtype=np.uint32))
        out,state=resolve(c,[True,False],[0,0],previous)
        np.testing.assert_array_equal(state,previous[1])
        np.testing.assert_array_equal(out,c)

if __name__=='__main__': unittest.main()

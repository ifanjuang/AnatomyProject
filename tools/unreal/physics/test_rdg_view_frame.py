"""Reference checks for RDG depth-key algebra. Does not execute UE/HLSL."""
from dataclasses import dataclass, replace
import unittest
import uuid
import numpy as np


def keys(z):
    z=np.asarray(z,dtype=np.float32)
    valid=np.isfinite(z)&(z>0)
    out=np.full(z.shape,np.iinfo(np.uint32).max,dtype=np.uint32)
    out[valid]=np.bitwise_not((-z[valid]).view(np.uint32))
    return out


def evaluate(packed,mins,maxs,owners,rows,valid,depth):
    """Object-local Guwinston 256-splat chunk convention."""
    p=np.asarray(packed)
    n=len(p); c=(n+255)//256
    if p.dtype!=np.uint16 or p.shape!=(n,3) or mins.shape!=(c,3) or maxs.shape!=(c,3):
        raise ValueError('bad packed layout')
    if owners.shape!=(n,) or rows.ndim!=3 or rows.shape[1:]!=(3,4) or valid.shape!=(len(rows),):
        raise ValueError('bad face layout')
    chunk=np.arange(n)//256
    lo=mins[chunk]; hi=maxs[chunk]
    pos=lo+(hi-lo)*(p.astype(np.float32)/np.float32(65535))
    for i,face in enumerate(owners):
        if 0<=face<len(rows) and valid[face]:
            pos[i]=rows[face,:,:3]@pos[i]+rows[face,:,3]
    z=pos@depth[:3]+depth[3]
    return keys(z),np.arange(n,dtype=np.uint32)


@dataclass(frozen=True)
class Ticket:
    family: uuid.UUID
    binding: uuid.UUID
    view: uuid.UUID
    generation: int
    step: int
    eye: int


class ViewFrameTests(unittest.TestCase):
    def setUp(self):
        self.p=np.zeros((257,3),np.uint16)
        self.p[1,0]=65535
        self.lo=np.array([[0,0,10],[-60,0,30]],np.float32)
        self.hi=np.array([[100,0,10],[-60,0,30]],np.float32)
        self.owners=np.full(257,-1,np.int32); self.owners[[0,256]]=0
        self.rows=np.eye(3,4,dtype=np.float32)[None]; self.rows[0,0,3]=50
        self.valid=np.array([True])
    def test_depth_keys_and_chunk_boundary(self):
        for eye in (0,1):
            k,v=evaluate(self.p,self.lo,self.hi,self.owners,self.rows,self.valid,
                         np.array([1,0,0,20*eye],np.float32))
            np.testing.assert_array_equal(k[[0,1,2,256]],keys([50+20*eye,100+20*eye,20*eye,-10+20*eye]))
            np.testing.assert_array_equal(v,np.arange(257,dtype=np.uint32))
            self.assertLess(k[1],k[0])
    def test_unqualified_face_is_static(self):
        self.valid[:]=False
        k,_=evaluate(self.p,self.lo,self.hi,self.owners,self.rows,self.valid,np.array([1,0,0,0],np.float32))
        self.assertEqual(k[0],np.iinfo(np.uint32).max)
        self.assertEqual(k[1],keys([100])[0])
    def test_nonfinite_and_stable_order(self):
        z=np.array([1.,4.,4.,0.,-1.,np.inf,np.nan,2.],np.float32)
        k=keys(z)
        np.testing.assert_array_equal(np.argsort(k,kind='stable'),[1,2,7,0,3,4,5,6])
        self.assertTrue(np.all(k[[3,4,5,6]]==np.iinfo(np.uint32).max))
    def test_order_matches_numeric_depth(self):
        rng=np.random.default_rng(20261205)
        z=np.exp(rng.uniform(-20,20,10000)).astype(np.float32)
        np.testing.assert_array_equal(np.argsort(keys(z),kind='stable'),np.argsort(-z,kind='stable'))
    def test_view_dependent_order(self):
        p=np.array([[0,65535,0],[65535,0,0]],np.uint16)
        lo=np.zeros((1,3),np.float32); hi=np.ones((1,3),np.float32)
        owners=np.array([-1,-1],np.int32)
        a,_=evaluate(p,lo,hi,owners,self.rows,self.valid,np.array([1,0,0,1],np.float32))
        b,_=evaluate(p,lo,hi,owners,self.rows,self.valid,np.array([0,1,0,1],np.float32))
        np.testing.assert_array_equal(np.argsort(a),[1,0])
        np.testing.assert_array_equal(np.argsort(b),[0,1])
    def test_snapshot_identity(self):
        first=Ticket(uuid.uuid4(),uuid.uuid4(),uuid.uuid4(),1,1,0)
        self.assertEqual(first,replace(first))
        for field in ('family','binding','view'):
            self.assertNotEqual(first,replace(first,**{field:uuid.uuid4()}))
        for field,value in (('generation',2),('step',2),('eye',1)):
            self.assertNotEqual(first,replace(first,**{field:value}))
    def test_latched_placement_row_vector_depth(self):
        # Nonidentity placement and view, with translation on the last row.
        local=np.array([[0,2,0,0],[-2,0,0,0],[0,0,2,0],[7,11,13,1]],np.float32)
        view=np.array([[0,0,1,0],[0,1,0,0],[-1,0,0,0],[2,3,5,1]],np.float32)
        p=np.array([4,8,2,1],np.float32)
        expected=((p@local)@view)[2]
        column=(local@view)[:,2]
        self.assertEqual(p@column,expected)
        self.assertNotEqual(p@(view@local)[:,2],expected)
    def test_bad_layout(self):
        with self.assertRaises(ValueError):
            evaluate(self.p,self.lo[:1],self.hi,self.owners,self.rows,self.valid,np.array([1,0,0,0],np.float32))

if __name__=='__main__': unittest.main()

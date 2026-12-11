import unittest
import numpy as np
from gaussian_lod_reference import build_forest, source_ids_for, affine_node, select_cut

SHA="a"*64


def inputs():
    x=np.array([[0,0,1],[.01,0,1],[.02,0,1],[.03,0,1],
                [0,.001,1],[.01,.001,1],[.02,.001,1],[.03,.001,1.]])
    s=np.repeat(np.diag([1e-6,4e-6,9e-6])[None],len(x),axis=0)
    w=np.arange(1,len(x)+1,dtype=float)
    ids=np.arange(2**40,2**40+len(x),dtype=np.uint64)
    keys=np.array([[0,4,0,1]]*4+[[0,5,0,1],[0,4,1,1],[0,4,0,2],[0,-1,0,1]])
    return x,s,w,ids,keys


class GaussianLODTests(unittest.TestCase):
    def test_partition_and_source_ids(self):
        x,s,w,ids,k=inputs()
        f=build_forest(x,s,w,ids,k,SHA)
        self.assertEqual(f.leaf_count,8)
        self.assertEqual(len(f.nodes),11)
        self.assertEqual(len(f.roots),5)
        self.assertEqual(sorted(i for r in f.roots for i in source_ids_for(f,r)),
                         list(map(int,ids)))
        for r in f.roots:
            n=f.nodes[r]
            self.assertTrue(all(f.nodes[j].key==n.key for j in range(len(x))
                            if int(ids[j]) in source_ids_for(f,r)))
        self.assertEqual([n.source_id for n in f.nodes[:8]],list(map(int,ids)))

    def test_affine_commutation_and_envelope(self):
        x,s,w,ids,k=inputs()
        f=build_forest(x,s,w,ids,k,SHA)
        root=next(r for r in f.roots if f.nodes[r].count==4)
        F=np.array([[1.2,.3,0],[0,.8,.2],[0,0,1.1]])
        t=np.array([1.,-.3,.2])
        mean,cov,lo,hi=affine_node(f.nodes[root],F,t)
        transformed=build_forest(x@F.T+t,F[None]@s@F.T,w,ids,k,SHA)
        r=next(r for r in transformed.roots if transformed.nodes[r].count==4)
        np.testing.assert_allclose(mean,transformed.nodes[r].mean,atol=1e-12)
        np.testing.assert_allclose(cov,transformed.nodes[r].covariance,atol=1e-12)
        for j in range(4):
            m,c,_,_=affine_node(f.nodes[j],F,t)
            extent=f.sigma*np.sqrt(np.diag(c))
            self.assertTrue(np.all(lo<=m-extent+1e-12))
            self.assertTrue(np.all(hi>=m+extent-1e-12))

    def test_stereo_cut_and_interaction(self):
        f=build_forest(*inputs(),SHA)
        m=len(f.nodes)
        errors=np.zeros((2,m))
        resident=np.ones(m,bool)
        fine=np.zeros(f.leaf_count,bool)
        root=next(r for r in f.roots if f.nodes[r].count==4)
        self.assertIn(root,select_cut(f,errors,resident,fine,1.))
        # One eye requires refinement; no duplicate parent and descendants.
        errors[1,root]=2.
        cut=select_cut(f,errors,resident,fine,1.)
        self.assertNotIn(root,cut)
        self.assertTrue(all(c in cut for c in f.nodes[root].children))
        fine[0]=True
        cut=select_cut(f,errors,resident,fine,1.)
        self.assertIn(0,cut)
        leaves=[i for c in cut for i in source_ids_for(f,c)]
        self.assertEqual(len(leaves),len(set(leaves)))
        self.assertEqual(sorted(leaves),sorted(int(v) for v in inputs()[3]))

    def test_unqualified_payload_and_missing_leaf(self):
        f=build_forest(*inputs(),SHA)
        m=len(f.nodes)
        errors=np.full((2,m),np.inf)
        resident=np.ones(m,bool)
        fine=np.zeros(f.leaf_count,bool)
        self.assertEqual(set(select_cut(f,errors,resident,fine,1.)),set(range(8)))
        resident[0]=False
        with self.assertRaises(RuntimeError):
            select_cut(f,errors,resident,fine,1.)

    def test_invalid_inputs(self):
        x,s,w,ids,k=inputs()
        with self.assertRaises(ValueError):
            build_forest(x,s,w,np.zeros_like(ids),k,SHA)
        with self.assertRaises(ValueError):
            build_forest(x,s,w,ids,k,"unknown")
        s[0,0,0]=-1
        with self.assertRaises(ValueError):
            build_forest(x,s,w,ids,k,SHA)

import unittest
import numpy as np
from gaussian_lineage import packed_rows, emission_lineage, compose_lineage

SHA="e"*64


class GaussianLineageTests(unittest.TestCase):
    def test_inverse_mapping(self):
        p,q=packed_rows(SHA,SHA,[2,0,3,1],4)
        np.testing.assert_array_equal(p[q],np.arange(4))
        np.testing.assert_array_equal(q[p],np.arange(4))
        source=np.array([10,20,30,40])
        np.testing.assert_array_equal(source[p],[30,10,40,20])
        for bad in ([2,0,2,1],[2,0,4,1],[-1,0,3,1],[2.,0.,3.,1.]):
            with self.assertRaises(ValueError):
                packed_rows(SHA,SHA,bad,4)
        with self.assertRaises(ValueError):
            packed_rows(SHA,"a"*64,p,4)

    def test_emission_order_is_not_group_order(self):
        keys=np.array([[0,1,0,0],[0,2,0,0],[0,1,0,0],[0,2,0,0],[0,-1,0,0]])
        # group 0=(0,2); group 1=(1,3). Row 2 is skipped, not emitted.
        o,m,k=emission_lineage([2,4,1,0,3],[0,2,4],[0,2,1,3],
                              [0,1,0,1,-1],[0,1],keys)
        np.testing.assert_array_equal(o,[0,1,3,5])
        np.testing.assert_array_equal(m,[4,1,3,0,2])
        np.testing.assert_array_equal(k,keys[[4,1,0]])

    def test_composition(self):
        o,m=compose_lineage([0,1,3,5],[4,1,3,0,2],[0,2,3],[2,1,0])
        np.testing.assert_array_equal(o,[0,4,5])
        np.testing.assert_array_equal(m,[0,2,1,3,4])
        with self.assertRaises(ValueError):
            compose_lineage([0,1,3,5],[4,1,3,0,2],[0,2,3],[2,2,0])

    def test_cross_owner_and_unknown_rejected(self):
        k=np.zeros((3,4),dtype=np.int32)
        for key in ([0,1,0,0],[0,0,1,0],[0,0,0,1],[0,-1,0,0]):
            k[1]=key
            with self.assertRaises(ValueError):
                emission_lineage([2,0,1],[0,2],[0,1],[0,0,-1],[0],k)

    def test_csr_disagreement(self):
        k=np.zeros((3,4),dtype=np.int64)
        for off,mem,g,mins in [([0,2],[0,1],[0,-1,-1],[0]),
                               ([0,2],[0,0],[0,0,-1],[0]),
                               ([0,2],[0,1],[0,0,-1],[1]),
                               ([0,3],[0,1],[0,0,-1],[0])]:
            with self.assertRaises(ValueError):
                emission_lineage([0,1,2],off,mem,g,mins,k)

    def test_no_merges(self):
        o,m,k=emission_lineage([1,0],[0],np.array([],dtype=np.int64),
                               [-1,-1],np.array([],dtype=np.int64),np.zeros((2,4),int))
        np.testing.assert_array_equal(o,[0,1,2])
        np.testing.assert_array_equal(m,[1,0])

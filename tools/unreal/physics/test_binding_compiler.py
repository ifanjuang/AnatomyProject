import unittest
import numpy as np
from binding_compiler import Compiler

class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.x=np.array([[0.,0,0],[1,0,0],[0,1,0],[0,0,1],[1,1,1]])
        self.t=np.array([[0,1,2,3],[4,2,1,3]])
        self.c=Compiler(self.x,self.t,[7,7],leaf_size=1)
        self.s=np.eye(3)*.0001
    def test_interior(self):
        a=self.c.classify([.2]*3,self.s,7)
        self.assertEqual((a.mode,a.owner),('affine',0))
    def test_plane(self):
        a=self.c.classify([1/3]*3,self.s,7)
        self.assertEqual((a.mode,a.owner,a.neighbor,a.face),('plane',0,1,0))
        self.assertLess(a.omitted_mass_bound,.001)
    def test_multiple_faces(self):
        self.assertEqual(self.c.classify([.49,.49,.01],self.s,7).mode,'complex')
    def test_compartment(self):
        c=Compiler(self.x,self.t,[7,8])
        self.assertEqual(c.classify([1/3]*3,self.s,7).mode,'complex')
        self.assertEqual(c.classify([.6]*3,self.s,7).mode,'unbound')
    def test_outside(self):
        self.assertEqual(self.c.classify([2]*3,self.s,7).mode,'unbound')
    def test_invalid(self):
        for t in ([[0,1,2,3],[0,1,2,3]],[[0,2,1,3]],[[0,1,2,5]]):
            with self.assertRaises(ValueError): Compiler(self.x,t,[7]*len(t))
        with self.assertRaises(ValueError): self.c.classify([.2]*3,-self.s,7)
    def test_overlap(self):
        x=np.vstack((self.x,self.x[:4]+.02))
        c=Compiler(x,[[0,1,2,3],[5,6,7,8]],[7,7])
        self.assertEqual(c.classify([.2]*3,self.s,7).mode,'ambiguous')
    def test_anisotropy(self):
        p=[.27,.27,.27]; n=np.ones(3)/np.sqrt(3)
        self.assertEqual(self.c.classify(p,self.s,7).mode,'affine')
        self.assertEqual(self.c.classify(p,self.s+.005*np.outer(n,n),7).mode,'plane')
        self.assertEqual(self.c.classify(p,self.s+.02*np.outer(n,n),7).mode,'complex')
    def test_scale_invariance(self):
        p=np.ones(3)/3
        a=self.c.classify(p,self.s,7)
        c=Compiler(self.x*.01,self.t,[7,7]); b=c.classify(p*.01,self.s*.0001,7)
        self.assertEqual(a.mode,b.mode)
        self.assertAlmostEqual(a.omitted_mass_bound,b.omitted_mass_bound)
    def test_nonmanifold(self):
        x=np.vstack((self.x,[2,2,2]))
        with self.assertRaises(ValueError): Compiler(x,[[0,1,2,3],[4,2,1,3],[5,2,1,3]],[7]*3)
    def test_coverage_bound(self):
        p=np.array([.27]*3); n=np.ones(3)/np.sqrt(3)
        s=self.s+.01*np.outer(n,n)
        a=self.c.classify(p,s,7,epsilon=.01)
        self.assertEqual(a.mode,'plane')
        self.assertLess(a.omitted_mass_bound,.01)
        # The six exterior half-space probabilities form a union bound.
        expected=self.c.risks(p,s,0)[1:].sum()+self.c.risks(p,s,1)[1:].sum()
        self.assertAlmostEqual(a.omitted_mass_bound,expected)

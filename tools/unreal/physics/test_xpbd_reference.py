import unittest
from xpbd_reference import ReferenceSolver, Edge, norm, sub
from material_field import smootherstep, blend

class SolverTests(unittest.TestCase):
    def make(self):
        return ReferenceSolver([(0,0,0),(0,0,1)], [0,1],
                               [Edge(0,1,1,1e-4)], (0,0,-9.81))
    def test_equilibrium(self):
        s=self.make()
        for _ in range(120):
            s.step(1/120,gravity=(0,0,-9.81))
        self.assertEqual(tuple(s.x),s.rest)
    def test_force(self):
        s=self.make()
        for _ in range(240):
            s.step(1/120,gravity=(0,0,-9.81),forces={1:(0,0,10)})
        self.assertEqual(s.x[0],(0,0,0))
        self.assertAlmostEqual(s.x[1][2],1.001,places=4)
    def test_anchor(self):
        s=self.make()
        s.step(1/120,gravity=(0,0,-9.81),anchors={0:(0,0,.1)})
        self.assertEqual(s.x[0],(0,0,.1))
    def test_gradient(self):
        p=[(0,0,i*.01) for i in range(21)]
        edges=[Edge(i,i+1,.01,blend([1e-6,1e-3],
               [1-smootherstep((i+.5)/20),smootherstep((i+.5)/20)],True))
               for i in range(20)]
        s=ReferenceSolver(p,[0]+[1]*20,edges)
        for _ in range(120):
            s.step(1/120,forces={20:(0,0,.1)},iterations=32)
        self.assertEqual(s.x[0],p[0])
        self.assertGreater(s.x[-1][2],p[-1][2])
        self.assertTrue(all(a.compliance<b.compliance for a,b in zip(edges,edges[1:])))
    def test_invalid_anchor(self):
        with self.assertRaises(ValueError):
            self.make().step(.01,anchors={1:(0,0,2)})

if __name__=="__main__":
    unittest.main()

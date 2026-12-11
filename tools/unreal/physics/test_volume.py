import unittest
from xpbd_reference import ReferenceSolver, Tet, volume_gradients

P=[(0.,0.,0.),(.1,0.,0.),(0.,.1,0.),(0.,0.,.1)]

class VolumeTests(unittest.TestCase):
    def test_gradient(self):
        v,g=volume_gradients(P)
        self.assertAlmostEqual(v,.001/6)
        for i in range(4):
            for j in range(3):
                q=[list(p) for p in P]
                q[i][j]+=1e-6
                self.assertAlmostEqual((volume_gradients(q)[0]-v)/1e-6,g[i][j],places=8)
    def test_compression(self):
        s=ReferenceSolver(P,[0,0,0,1],[],tets=[Tet((0,1,2,3),0.)])
        for _ in range(60):
            s.step(1/120,forces={3:(0,0,-10)})
        self.assertAlmostEqual(volume_gradients(s.x)[0],volume_gradients(P)[0],places=10)
        self.assertEqual(s.x[:3],P[:3])
    def test_inverted_rest(self):
        with self.assertRaises(ValueError):
            ReferenceSolver(P,[0,0,0,1],[],tets=[Tet((0,2,1,3),0.)])
    def test_default_gravity(self):
        s=ReferenceSolver(P,[0,0,0,1],[],reference_gravity=(0,0,-9.81))
        s.step(1/120)
        self.assertEqual(s.x,P)

if __name__=="__main__":
    unittest.main()

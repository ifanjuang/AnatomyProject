import unittest
from xpbd_reference import ReferenceSolver, Tet

class SafetyTests(unittest.TestCase):
    def test_rollback(self):
        p=[(0,0,0),(1,0,0),(0,1,0),(0,0,1)]
        for z in (-1,0,.001):
            s=ReferenceSolver(p,[0]*4,[],tets=[Tet((0,1,2,3),0)])
            before=(s.x[:],s.v[:])
            with self.assertRaises(FloatingPointError):
                s.step(.01,anchors={3:(0,0,z)})
            self.assertEqual((s.x,s.v),before)
            s.step(.01,anchors={3:(0,0,.9)})
            self.assertEqual(s.x[3],(0,0,.9))
    def test_invalid_ratio(self):
        s=ReferenceSolver([(0,0,0)],[1],[])
        with self.assertRaises(ValueError):
            s.step(.01,min_volume_ratio=0)

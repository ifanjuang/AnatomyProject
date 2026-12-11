import unittest
from collections import Counter
from itertools import combinations
from volume_fixture import build
from tissue_field import Tissue
from xpbd_reference import volume_gradients

class FixtureTests(unittest.TestCase):
    def test_mass_volume_and_faces(self):
        t=Tissue(1000,1000,2000,1000,4,0)
        for n in (1,2,4):
            p,m,tets=build(n,n,n,(.2,.3,.4),t)
            self.assertEqual(len(tets),6*n**3)
            self.assertAlmostEqual(sum(m),24.)
            self.assertTrue(all(x>0 for x in m))
            self.assertAlmostEqual(sum(volume_gradients([p[i] for i in tet.indices])[0] for tet in tets),.024)
            faces=Counter(tuple(sorted(f)) for tet in tets for f in combinations(tet.indices,3))
            self.assertTrue(all(c in (1,2) for c in faces.values()))
            self.assertEqual(sum(c==1 for c in faces.values()),12*n*n)

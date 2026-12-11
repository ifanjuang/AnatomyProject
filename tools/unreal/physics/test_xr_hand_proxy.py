import unittest
import numpy as np
from xr_hand_proxy import build_hand, signed_distance, Pinch, SEGMENTS

class XRHandTests(unittest.TestCase):
    def setUp(self):
        self.p=np.zeros((26,3))
        self.p[0]=[0,.03,0]
        self.p[1]=[0,0,0]
        for j in range(2,26):
            self.p[j]=[(j//5-2)*.018,.04+(j%5)*.02,0]
        self.r=np.full(26,.008)
        self.valid=np.ones(26,bool)

    def test_sides_and_stable_ids(self):
        a=build_hand("left",self.p,self.r,self.valid)
        b=build_hand("right",self.p,self.r,self.valid)
        self.assertGreater(len(a),20)
        self.assertEqual([x.primitive_id+100 for x in a],[x.primitive_id for x in b])
        self.assertEqual(len(set(x.primitive_id for x in a)),len(a))

    def test_loss_invalidates_contact(self):
        self.valid[1]=False
        self.assertEqual(build_hand("left",self.p,self.r,self.valid),())
        self.valid[1]=True
        self.valid[10]=False
        a=build_hand("left",self.p,self.r,self.valid)
        self.assertNotIn(SEGMENTS.index((9,10)),[x.primitive_id for x in a])
        self.assertNotIn(len(SEGMENTS)+1,[x.primitive_id for x in a])

    def test_radius_and_distance(self):
        a=build_hand("left",self.p,self.r,self.valid)
        c=a[0]
        mid=(c.a+c.b)/2
        q=np.stack([mid,mid+[0,0,.02]])
        np.testing.assert_allclose(signed_distance(q,c),[-.008,.012])
        self.r[0]=0
        self.assertEqual(build_hand("left",self.p,self.r,self.valid),())

    def test_pinch_hysteresis(self):
        p=Pinch()
        self.assertTrue(p.update(.003,True))
        self.assertTrue(p.update(.008,True))
        self.assertFalse(p.update(.013,True))
        self.assertFalse(p.update(.008,True))
        self.assertTrue(p.update(.003,True))
        self.assertFalse(p.update(.003,False))

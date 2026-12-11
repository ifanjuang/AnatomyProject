import unittest
from synthetic_views import select
class SyntheticTest(unittest.TestCase):
    def test_selection(self):
        def c(i,a,**kw): return dict(dict(image=str(i),angle_deg=a,overlap=.9,consistency=.95,sharpness=.9,pose_verified=True),**kw)
        r=select(dict(anchor='original',candidates=[c(1,-15),c(2,15),c(3,16),c(4,30),c(5,-30),c(6,25,pose_verified=False),c(7,20,consistency=.1)]))
        self.assertEqual(len(r['selected']),4); self.assertTrue(r['anchor']['locked']); self.assertFalse(r['fusion_performed']); self.assertTrue(all(not x['may_modify_anchor'] for x in r['selected']))
        self.assertEqual(len(r['rejected']),3)
    def test_fail_closed(self):
        self.assertFalse(select(dict(anchor='a',candidates=[dict(image='b')]))['selected'])
        with self.assertRaises(ValueError): select(dict(anchor='a',candidates=[dict(image='a')]))

import unittest
import numpy as np
from keyframe_analyzer import preview,features,measure
from synthetic_views import select

class KeyframeTest(unittest.TestCase):
    def test_metrics(self):
        rgb=np.random.default_rng(42).integers(0,256,(240,320,3),dtype=np.uint8)
        g=preview(rgb); f=features(g); m=measure(g,g,f,f)
        self.assertGreater(m['feature_matches'],0)
        self.assertGreater(m['sharpness_raw'],0)
        self.assertFalse(select(dict(anchor='a',candidates=[dict(image='b',pose_verified=False,**m)]))['selected'])
    def test_blank(self):
        g=preview(np.zeros((100,100,3),dtype=np.uint8)); f=features(g)
        self.assertEqual(measure(g,g,f,f)['feature_matches'],0)

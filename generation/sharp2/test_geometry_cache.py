import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from geometry_cache import refine_frame

class GeometryCacheTests(unittest.TestCase):
    def test_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); cache=root/'shared'; frame={'name':'000000','focal_px':100.}
            for job in ('a','b','c'):
                p=root/job/'cache'; p.mkdir(parents=True); np.savez(p/'000000.npz',depth=np.ones((8,8),np.float32))
            refine_frame(root/'a',frame,'normals',cache)
            with patch('semantic_geometry.refine',side_effect=AssertionError('unexpected recompute')):
                refine_frame(root/'b',frame,'normals',cache)
            with patch('semantic_geometry.refine',wraps=__import__('semantic_geometry').refine) as fn:
                refine_frame(root/'c',dict(frame,focal_px=101.),'normals',cache); self.assertEqual(fn.call_count,1)
    def test_invalid_optional_input_falls_back(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); (p/'cache').mkdir(); (p/'semantic').mkdir(); d=np.ones((8,8),np.float32)
            np.savez(p/'cache'/'a.npz',depth=d); np.savez(p/'semantic'/'a.normals.npz',normals=np.zeros((2,2,3)))
            self.assertEqual(refine_frame(p,{'name':'a','focal_px':100},'normals')['status'],'fallback')
            with np.load(p/'semantic'/'a.refined.npz') as data: np.testing.assert_array_equal(data['depth'],d)

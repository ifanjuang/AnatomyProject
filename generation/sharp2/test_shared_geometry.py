import unittest,tempfile
from unittest.mock import patch
import numpy as np
from shared_geometry import get_maps
class SharedGeometryTest(unittest.TestCase):
    def test_exact_cache(self):
        d=np.ones((8,9),np.float32)
        with tempfile.TemporaryDirectory() as t:
            a=get_maps(d,20,cache_root=t)
            with patch('shared_geometry.analyze',side_effect=AssertionError('unexpected compute')):
                b=get_maps(d.copy(),20,cache_root=t)
            for k in a: np.testing.assert_array_equal(a[k],b[k])
            c=get_maps(d,20,near=2,cache_root=t)
            self.assertFalse(c['kept'].any())

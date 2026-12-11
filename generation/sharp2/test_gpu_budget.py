import unittest
from unittest.mock import Mock
from gpu_budget import GIB,budget,configure,depth_admission

class BudgetTests(unittest.TestCase):
    def test_4090_measured_cases(self):
        p=budget(int(22.5*GIB),24*GIB)
        self.assertAlmostEqual(p['allocator_limit_bytes']/GIB,18.9,places=5)
        self.assertEqual(depth_admission('l',4,p)['inference_mp'],4)
        depth_admission('l',8,p)
        with self.assertRaisesRegex(RuntimeError,'No silent downsampling'):depth_admission('l',25.96,p)
    def test_low_memory_and_precision(self):
        with self.assertRaises(RuntimeError):budget(3*GIB,24*GIB)
        p=budget(15*GIB,24*GIB)
        with self.assertRaises(RuntimeError):depth_admission('l',4,p,'fp32')
    def test_configure_calls_allocator(self):
        t=Mock();t.cuda.mem_get_info.return_value=(22*GIB,24*GIB)
        p=configure(t,Mock());t.cuda.set_per_process_memory_fraction.assert_called_once_with(p['fraction'])
    def test_invalid_inputs(self):
        with self.assertRaises(RuntimeError):budget(25*GIB,24*GIB)
        with self.assertRaises(ValueError):depth_admission('l',float('nan'),budget(22*GIB,24*GIB))
    def test_analysis_size_matches_preflight(self):
        from engine import analysis_dimensions,resize_source
        import numpy as np
        rgb=np.zeros((600,400,3),np.uint8)
        resized,f=resize_source(rgb,1000,.1)
        self.assertEqual(resized.shape[:2],analysis_dimensions(600,400,.1))
        self.assertAlmostEqual(f,1000*resized.shape[1]/400)

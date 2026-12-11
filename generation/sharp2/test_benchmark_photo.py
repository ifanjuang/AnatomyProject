import unittest
from pathlib import Path
from benchmark_photo import commands, select_focal

class BenchmarkTests(unittest.TestCase):
    def test_metadata_precedes_approximation(self):
        m=dict(width=4160,height=6240,focal_px=9240,source='EXIF')
        self.assertEqual(select_focal(m,0,52.5),(9240,'EXIF'))
        self.assertEqual(select_focal(m,9000)[0],9000)
    def test_missing_and_equivalent(self):
        m=dict(width=4160,height=6240,focal_px=0,source='auto')
        with self.assertRaises(ValueError):select_focal(m)
        self.assertAlmostEqual(select_focal(m,0,52.5)[0],9100.0,delta=0.01)
    def test_shared_camera(self):
        all_cmd=commands(Path('image.jpg'),Path('test'),9100,'l',4,2500000)
        self.assertEqual([x[0] for x in all_cmd],['adaptive','surface','bounded','original'])
        for _,cmd in all_cmd:
            self.assertEqual(cmd[cmd.index('--focal')+1],'9100')
            self.assertIn('--near=0',cmd);self.assertIn('--far=0',cmd)

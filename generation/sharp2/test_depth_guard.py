import json,tempfile,unittest
from pathlib import Path
import numpy as np
from depth_report import collapse_check
from compare_cached import commands

class GuardTest(unittest.TestCase):
    def test_observed_collapse(self):
        d=np.linspace(.348,1.468,10000)
        z=np.r_[np.full(6412,.0003038),np.full(3588,.9)]
        r=collapse_check(d,z)
        self.assertEqual(r['status'],'failed')
        self.assertAlmostEqual(r['fraction_below_threshold'],.6412)
    def test_normal_and_uniform_offset(self):
        d=np.linspace(.35,1.47,1000)
        for k in (1,1/3.4,3.4):self.assertEqual(collapse_check(d,d*k)['status'],'passed')
    def test_invalid(self):
        self.assertEqual(collapse_check(np.ones(5),[1,np.nan,0])['status'],'failed')
        with self.assertRaises(ValueError):collapse_check(np.ones(5),[0,0])
    def test_commands_use_same_cache_parameters(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'cache').mkdir();s=dict(source=[['photo.jpg',12,34]],start=0,end=None,step=1,focal=1429.,model='h',precision='auto',temporal='buffered',window=16,overlap=4,max_mp=1.5,lens_mode='corrected',distortion='0,0,0,0,0')
            (p/'cache'/'depth_manifest.json').write_text(json.dumps(dict(signature=s)))
            (p/'animation.json').write_text(json.dumps(dict(kind='image',metric_scale=1.)))
            a,b=commands(p);self.assertEqual(a[:-1],b[:-2]);self.assertIn('--model=h',a);self.assertIn('--focal=1429.0',a);self.assertIn('--max-mp=1.5',a);self.assertIn('--grade-profile=bounded',b)

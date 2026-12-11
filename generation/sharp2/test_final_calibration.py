import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from calibration import evaluate_reference,normalized_reference
from calibration_ui import display_pixel
from engine import depth_signature,seal_depth

class CalibrationTests(unittest.TestCase):
    def test_click_mapping(self):
        self.assertEqual(display_pixel(200,150,100,100,200,100,1001,501),(500,250))
        with self.assertRaises(ValueError):display_pixel(99,150,100,100,200,100,1001,501)
    def test_resolution_and_final_depth(self):
        ref=normalized_reference([0,.5],[1,.5],3.)
        preview=evaluate_reference(np.full((5,5),2.),4.,ref)
        final=evaluate_reference(np.full((9,9),4.),8.,ref)
        self.assertAlmostEqual(preview['metric_scale'],1.5);self.assertAlmostEqual(final['metric_scale'],.75)
    def test_invalid(self):
        with self.assertRaises(ValueError):normalized_reference([1.01,0],[0,1],1)
        with self.assertRaises(ValueError):normalized_reference([0,0],[0,0],1)
        with self.assertRaises(ValueError):evaluate_reference(np.zeros((5,5)),4,dict(a=[0,0],b=[1,1],distance_m=2))
    def test_cli_resume_direct_end_to_end(self):
        self._cli_resume_direct("adaptive")
    def test_cli_resume_surface_end_to_end(self):
        self._cli_resume_direct("surface")
    def _cli_resume_direct(self,sampling):
        # A synthetic, sealed depth cache stands in for DP2; no neural model or GPU used.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/'source.png'; rgb=np.full((9,9,3),100,np.uint8); Image.fromarray(rgb).save(src)
            prev=root/'previous'; cache=prev/'cache'; cache.mkdir(parents=True)
            settings=SimpleNamespace(input=str(src),start=0,end=None,step=1,focal=0.,model='l',precision='auto',temporal='buffered',window=16,overlap=4,max_mp=0.,lens_mode='corrected',distortion='0,0,0,0,0')
            d=np.full((9,9),4,np.float32); np.savez(cache/'000000.npz',depth=d,focallength_px=8.);Image.fromarray(rgb).save(cache/'000000.png')
            (cache/'depth_manifest.json').write_text(json.dumps(dict(signature=depth_signature(settings),frames=[dict(name='000000',frame=0,timestamp=None,width=9,height=9,focal_px=8.)])))
            seal_depth(prev); ref=normalized_reference([0,.5],[1,.5],3.)
            args=[sys.executable,str(Path(__file__).with_name('engine.py')),str(src),'--quality','direct','--formats','PLY,NPZ,PNG16,RGB,MAPS','--resume-depth',str(prev),'--calibration',json.dumps(ref),'--point-budget','81','--sampling',sampling]
            proc=subprocess.run(args,capture_output=True,text=True,timeout=60); self.assertEqual(proc.returncode,0,proc.stderr)
            progress=[json.loads(s.split('=',1)[1]) for s in proc.stdout.splitlines() if s.startswith('SHARP2_PROGRESS=')]
            self.assertEqual(progress[-1],dict(phase='sharp',done=1,total=1,complete=True))
            out=Path(next(s.split('=',1)[1] for s in proc.stdout.splitlines() if s.startswith('SHARP2_RESULT=')))
            meta=json.loads((out/'animation.json').read_text()); self.assertAlmostEqual(meta['metric_scale'],.75);self.assertEqual(meta['sampling'],sampling)
            with np.load(out/'NPZ'/'000000.npz') as f: np.testing.assert_allclose(f['depth'],3.)
            with np.load(out/'MAPS'/'000000.npz') as f:
                self.assertEqual(f['normals'].shape,(9,9,3)); self.assertTrue(f['kept'].all());np.testing.assert_allclose(f['normals'][4,4],[0,0,1])
            payload=(out/'PLY'/'000000.ply').read_bytes().split(b'end_header\n',1)[1]; arr=np.frombuffer(payload,dtype='<f4').reshape(-1,17)
            np.testing.assert_allclose(arr[:,2],3.); self.assertEqual(len(arr),81)
            with np.load(cache/'000000.npz') as f:np.testing.assert_allclose(f['depth'],4.)

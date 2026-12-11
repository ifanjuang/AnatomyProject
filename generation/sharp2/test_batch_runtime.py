import unittest,tempfile,json
from pathlib import Path
from types import SimpleNamespace
from batch_runtime import run
class BatchTest(unittest.TestCase):
    def test_isolated_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); views=[]
            for i in range(3):
                f=p/f'{i}.jpg'; f.write_bytes(bytes([i])); views.append(dict(image=f.name,focal_px=100+i,camera_to_world=[[1,0,0,i],[0,1,0,0],[0,0,1,0],[0,0,0,1]]))
            m=p/'views.json'; m.write_text(json.dumps(dict(convention='opencv_camera_to_world',views=views)))
            calls=[]
            def runner(cmd):
                calls.append(cmd); return SimpleNamespace(returncode=int(len(calls)==2))
            r=run(m,p/'out',['--max-mp','4'],runner)
            self.assertEqual(len(r),2); self.assertEqual(r[1]['exit_code'],1); self.assertNotEqual(r[0]['output'],r[1]['output']); self.assertIn('101.0',calls[1]); self.assertEqual(json.loads((Path(r[0]['output']).parent/'batch-report.json').read_text()),r)
            with self.assertRaises(ValueError): run(m,p/'out',['--focal=10'],runner)

import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from engine import depth_signature,seal_depth
from ply_audit import read_vertices,columns

class SurfaceCompareTests(unittest.TestCase):
    def test_compare_from_sealed_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'source.png';rgb=np.full((24,32,3),100,np.uint8);Image.fromarray(rgb).save(src)
            job=root/'job';cache=job/'cache';cache.mkdir(parents=True)
            settings=SimpleNamespace(input=str(src),start=0,end=None,step=1,focal=0.,model='l',precision='auto',temporal='buffered',window=16,overlap=4,max_mp=0.,lens_mode='corrected',distortion='0,0,0,0,0')
            d=np.full((24,32),2,np.float32);d[:,16:]=4
            np.savez(cache/'000000.npz',depth=d,focallength_px=24.);Image.fromarray(rgb).save(cache/'000000.png')
            (cache/'depth_manifest.json').write_text(json.dumps(dict(signature=depth_signature(settings),frames=[dict(name='000000',frame=0,timestamp=None,width=32,height=24,focal_px=24.)])))
            seal_depth(job);(job/'animation.json').write_text(json.dumps({'kind':'image','metric_scale':1.2}))
            original=(cache/'000000.npz').read_bytes()
            p=subprocess.run([sys.executable,str(Path(__file__).with_name('compare_surface.py')),str(job),'--budget','200'],capture_output=True,text=True,timeout=60)
            self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
            report=json.loads(next((job/'surface_comparisons').glob('*/comparison.json')).read_text())
            self.assertEqual(report['adaptive']['ply']['vertices'],report['surface']['ply']['vertices'])
            a,_=read_vertices(Path(report['adaptive']['job'])/'PLY'/'000000.ply');b,_=read_vertices(Path(report['surface']['job'])/'PLY'/'000000.ply')
            np.testing.assert_array_equal(columns(a,('x','y','z')),columns(b,('x','y','z')))
            del a,b
            self.assertEqual(original,(cache/'000000.npz').read_bytes())

import tempfile,unittest,json
from pathlib import Path
import numpy as np
from scene_maps import analyze,export

class SceneMapTests(unittest.TestCase):
    def test_plane_and_chunk_invariance(self):
        y,x=np.mgrid[:21,:31];d=(3/(1+.2*(x-15)/100+.1*(y-10)/100)).astype(np.float32)
        a=analyze(d,100,rows=3);b=analyze(d,100,rows=30)
        np.testing.assert_array_equal(a['normals'],b['normals']);n=np.array([.2,.1,1]);n=n/np.linalg.norm(n)
        np.testing.assert_allclose(a['normals'][1:-1,1:-1],np.broadcast_to(n,(19,29,3)),atol=2e-5)
        self.assertEqual(a['neighbor_support'][10,15],4);self.assertEqual(a['neighbor_support'][0,0],2)
    def test_edges_invalid_and_clip(self):
        d=np.ones((7,9),np.float32);d[:,5:]=3;d[3,3]=np.nan;a=analyze(d,20,far=2)
        self.assertTrue(a['depth_edges'][:,4:6].all());self.assertFalse(a['valid'][3,3]);self.assertTrue(np.isnan(a['normals'][3,3]).all());self.assertFalse(a['kept'][:,5:].any());self.assertTrue(a['valid'][:,5:].all());self.assertEqual(a['neighbor_support'][0,4],2)
    def test_export(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);report=export(p,'000000',np.ones((4,5),np.float32),20)
            self.assertEqual(len(list(p.glob('*.png'))),5);self.assertEqual(report['normal_fraction'],1)
            with np.load(p/'000000.npz') as data:self.assertEqual(data['normals'].shape,(4,5,3))
            self.assertIn('not learned confidence',json.loads((p/'000000.json').read_text())['support'])

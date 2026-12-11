import tempfile, unittest
from pathlib import Path
from sharp_cache import build
class SharpCacheTest(unittest.TestCase):
    def test_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); source=root/'source'; source.write_bytes(b'depth'); calls=[]
            for i,version in enumerate(['a','a','b']):
                job=root/str(i); job.mkdir(); checks=job/'checks'; checks.mkdir(); ply=job/'0.ply'; report=checks/'0.json'
                def generate():
                    calls.append(i); ply.write_bytes(b'ply'); report.write_text('{"status":"passed"}')
                self.assertEqual(build(ply,report,root/'cache',{},[source],version,generate),i==1)
                self.assertTrue(report.exists()); self.assertEqual(ply.read_bytes(),b'ply')
            self.assertEqual(calls,[0,2])

import tempfile, unittest
from pathlib import Path
from direct_cache import build
class DirectCacheTests(unittest.TestCase):
    def test_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); d=p/'depth'; r=p/'rgb'; d.write_bytes(b'd'); r.write_bytes(b'r'); c=p/'cache'; calls=[]
            for i,budget in enumerate((10,10,20,20)):
                dest=p/str(i); dest.mkdir(); out=dest/'000000.ply'
                if i==3: r.write_bytes(b'changed')
                def generate(): calls.append(i); out.write_bytes(b'ply')
                self.assertEqual(build(out,d,r,None,{'budget':budget},c,generate),i==1)
                self.assertEqual(out.read_bytes(),b'ply')
            self.assertEqual(calls,[0,2,3])

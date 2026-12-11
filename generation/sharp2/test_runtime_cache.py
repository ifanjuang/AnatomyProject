import tempfile,unittest
from pathlib import Path
from pipeline import Cache
from runtime_cache import publish,restore
class RuntimeCacheTests(unittest.TestCase):
    def test_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); c=Cache(p/'cache'); src=p/'a.npz';src.write_bytes(b'example');dest=p/'dest';dest.mkdir();key=c.key('sam',{},[],'1')
            publish(c,key,[src]);self.assertTrue(restore(c,key,dest));self.assertEqual((dest/src.name).read_bytes(),b'example');(c.root/key/src.name).write_bytes(b'bad');self.assertFalse(restore(c,key,dest))

            publish(c,key,[src]); self.assertTrue(restore(c,key,dest))
            self.assertEqual((dest/src.name).read_bytes(),b'example')
    def test_invalid_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            c=Cache(t); p=c.root/'bad'; p.mkdir(); (p/'complete.json').write_text('[1]'); self.assertFalse(c.valid('bad'))

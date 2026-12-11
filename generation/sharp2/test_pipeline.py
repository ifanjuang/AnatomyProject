import tempfile,unittest
from pathlib import Path
from pipeline import Cache
class CacheTest(unittest.TestCase):
    def test_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            c=Cache(d); k=c.key('depth',{'focal':100},[],'1'); p=Path(d)/k;p.mkdir();(p/'depth').write_bytes(b'abc');self.assertFalse(c.valid(k));c.commit(k,['depth']);self.assertTrue(c.valid(k));(p/'depth').write_bytes(b'abd');self.assertFalse(c.valid(k))
    def test_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            c=Cache(d);self.assertNotEqual(c.key('depth',{},['a'],'1'),c.key('depth',{},['b'],'1'))

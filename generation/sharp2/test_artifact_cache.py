import tempfile, unittest
from pathlib import Path
from pipeline import Cache
from artifact_cache import publish_entry, restore_entry, stage_key

class ArtifactCacheTests(unittest.TestCase):
    def test_publish_restore_verified(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); cache=Cache(root/'cache'); src=root/'a.bin'; src.write_bytes(b'abc')
            key=stage_key(cache,'x',config={'a':1},parents=[('p','h')],version='rev')
            publish_entry(cache,key,artifacts=[{'local_path':str(src),'kind':'output','node_id':'7'}],metadata={'x':1})
            self.assertTrue(cache.valid(key))
            out=restore_entry(cache,key,root/'out')
            self.assertTrue(out['cache_hit']); self.assertEqual((root/'out'/'a.bin').read_bytes(),b'abc')

    def test_version_required(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): stage_key(Cache(Path(td)),'x',config={},parents=[],version='')

if __name__=='__main__': unittest.main()

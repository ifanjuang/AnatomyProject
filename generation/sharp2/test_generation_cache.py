import tempfile, unittest
from pathlib import Path
from generator_cache import generate_cached
from generator_provider import GeneratedArtifact, GenerationResult

class FakeProvider:
    name='fake'
    def __init__(self): self.calls=0
    def generate(self,*,workflow,bindings,values,output_dir,input_image=None):
        self.calls+=1; output_dir.mkdir(parents=True,exist_ok=True); p=output_dir/'video.mp4'; p.write_bytes(b'vid')
        a=GeneratedArtifact(filename='video.mp4',subfolder='',kind='output',node_id='1',local_path=p)
        return GenerationResult(provider='fake',job_id='j',artifacts=[a],metadata={'provider':'fake'})

class GenerationCacheTests(unittest.TestCase):
    def test_hit_skips_provider(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); image=root/'i.png'; image.write_bytes(b'image'); p=FakeProvider()
            kw=dict(cache_root=root/'cache',fingerprint='modelsha',workflow={'1':{'class_type':'X','inputs':{}}},bindings={},values={'seed':1},input_image=image)
            r1=generate_cached(p,output_dir=root/'o1',**kw); r2=generate_cached(p,output_dir=root/'o2',**kw)
            self.assertEqual(p.calls,1); self.assertFalse(r1.metadata['cache_hit']); self.assertTrue(r2.metadata['cache_hit'])
            self.assertEqual((root/'o2'/'video.mp4').read_bytes(),b'vid')

    def test_named_control_image_changes_cache_key(self):
        class MultiProvider:
            name='fake'
            def __init__(self):self.calls=0
            def generate(self,*,workflow,bindings,values,output_dir,input_image=None,input_images=None):
                self.calls+=1;output_dir.mkdir(parents=True,exist_ok=True);q=output_dir/'video.mp4';q.write_bytes(str(self.calls).encode());a=GeneratedArtifact(filename='video.mp4',kind='output',node_id='1',local_path=q);return GenerationResult(provider='fake',job_id='j',artifacts=[a],metadata={})
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/'src.png';ctrl=root/'ctrl.png';src.write_bytes(b'src');ctrl.write_bytes(b'a');p=MultiProvider();base=dict(cache_root=root/'cache',fingerprint='x',workflow={'1':{'class_type':'X','inputs':{}}},bindings={},values={},input_image=src)
            generate_cached(p,output_dir=root/'o1',input_images={'silhouette_image':ctrl},**base)
            ctrl.write_bytes(b'b')
            generate_cached(p,output_dir=root/'o2',input_images={'silhouette_image':ctrl},**base)
            self.assertEqual(p.calls,2)

if __name__=='__main__': unittest.main()

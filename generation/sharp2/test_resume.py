import tempfile, unittest, json
from pathlib import Path
from types import SimpleNamespace
from engine import seal_depth, verify_depth, depth_signature
class ResumeTest(unittest.TestCase):
    def test_resume_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); src=p/'source.jpg'; src.write_bytes(b'image'); c=p/'cache'; c.mkdir()
            a=SimpleNamespace(input=str(src), **dict.fromkeys(('start','end','step','focal','model','precision','temporal','window','overlap','max_mp','lens_mode','distortion'),None))
            (c/'depth_manifest.json').write_text(json.dumps(dict(signature=depth_signature(a),frames=[dict(name='000000')])))
            for ext in ('npz','png'): (c/('000000.'+ext)).write_bytes(b'test')
            seal_depth(p); verify_depth(p,a)
            a.focal=100
            with self.assertRaises(ValueError): verify_depth(p,a)
            a.focal=None; (c/'000000.png').write_bytes(b'corrupt')
            with self.assertRaises(ValueError): verify_depth(p,a)

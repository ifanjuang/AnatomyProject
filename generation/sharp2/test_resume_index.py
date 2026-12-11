import unittest,tempfile,json
from pathlib import Path
from resume_index import find
class ResumeIndexTest(unittest.TestCase):
    def test_persistent_matching(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.jpg'; p.touch()
            for name,model,complete in [('01','l',True),('02','s',True),('03','l',False)]:
                c=p.parent/'a_Sharp2'/name/'cache'; c.mkdir(parents=True)
                (c/'depth_manifest.json').write_text(json.dumps({'signature':{'model':model,'source':[[str(p),p.stat().st_size,p.stat().st_mtime_ns]]}}))
                if complete: (c/'complete.json').touch()
            self.assertEqual(find(p,{'model':'l'}).name,'01')
            self.assertIsNone(find(p,{'model':'h'}))
            p.write_bytes(b'changed')
            self.assertIsNone(find(p,{'model':'l'}))

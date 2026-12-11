import json,tempfile,unittest
from pathlib import Path
import numpy as np
from roma_cache import validate_cached

class P:
    def __init__(self):self.calls=0
    def health(self):return {'weights_id':'w'*64}
    def validate(self,a,b,o,**kw):
        self.calls+=1;o=Path(o);o.mkdir(parents=True,exist_ok=True)
        (o/'roma_report.json').write_text(json.dumps({'accepted':True,'inlier_ratio':.8}))
        np.savez_compressed(o/'roma_dense.npz',candidate_confidence=np.ones((2,2),np.float32))
        return {'ok':True,'accepted':True,'report_json':str(o/'roma_report.json'),'dense_npz':str(o/'roma_dense.npz'),'metrics':{'x':1}}
class T(unittest.TestCase):
    def test_exact_cache(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);a=r/'a.png';b=r/'b.png';a.write_bytes(b'a');b.write_bytes(b'b');p=P()
            x=validate_cached(p,a,b,r/'o1',cache_root=r/'cache');y=validate_cached(p,a,b,r/'o2',cache_root=r/'cache')
            self.assertFalse(x['cache_hit']);self.assertTrue(y['cache_hit']);self.assertEqual(p.calls,1);self.assertTrue(y['accepted'])
if __name__=='__main__':unittest.main()

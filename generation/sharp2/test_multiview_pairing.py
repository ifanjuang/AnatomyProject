import json,tempfile,unittest
from pathlib import Path
import numpy as np
from multiview_pairing import plan_pairs

class PairPlanTests(unittest.TestCase):
    def fixture(self,r,n):
        imgs=[]
        for i in range(n):p=r/f'{i}.png';p.write_bytes(b'x');imgs.append(str(p.resolve()))
        ext=np.zeros((n,3,4),np.float32);ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1
        for i in range(n):ext[i,0,3]=-i*.1
        intr=np.tile(np.eye(3,dtype=np.float32),(n,1,1));intr[:,0,0]=intr[:,1,1]=100
        d=np.ones((n,8,8),np.float32)*5;c=np.ones_like(d);gp=r/'g.npz';np.savez(gp,extrinsics=ext,intrinsics=intr,depth=d,depth_conf=c)
        cj=r/'c.json';cj.write_text(json.dumps({'images':imgs}));return gp,cj
    def test_two_views_one_pair(self):
        with tempfile.TemporaryDirectory() as td:
            gp,cj=self.fixture(Path(td),2);p=plan_pairs(gp,cj);self.assertEqual(p['pair_count'],1)
    def test_four_views_get_cycle_budget(self):
        with tempfile.TemporaryDirectory() as td:
            gp,cj=self.fixture(Path(td),4);p=plan_pairs(gp,cj);self.assertGreaterEqual(p['pair_count'],4);self.assertTrue(any(x['role']=='constraint_cycle' for x in p['pairs']))
if __name__=='__main__':unittest.main()

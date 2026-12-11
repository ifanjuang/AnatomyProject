import json,tempfile,unittest
from pathlib import Path
import numpy as np
from two_pass_selector import prescreen,geometry_select

class SelectorTests(unittest.TestCase):
    def test_two_pass(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); a=root/'a.png';a.write_bytes(b'a'); cs=[]
            for i in range(8):
                p=root/f'{i}.png';p.write_bytes(str(i).encode());cs.append({'image':str(p),'frame_index':i*6,'sharpness_raw':100+i*10,'match_fraction':.5})
            m={'anchor':str(a),'candidates':cs}; pre=prescreen(m,6);self.assertEqual(len(pre['selected']),6)
            imgs=[str(a.resolve())]+[str(Path(x['image']).resolve()) for x in pre['selected']]
            n=len(imgs); ext=np.zeros((1,n,3,4),np.float32); ext[0,:,0,0]=1;ext[0,:,1,1]=1;ext[0,:,2,2]=1
            for i in range(1,n):ext[0,i,0,3]=-i*.1
            intr=np.tile(np.eye(3,dtype=np.float32),(1,n,1,1));intr[...,0,0]=100;intr[...,1,1]=100
            d=np.ones((1,n,8,8,1),np.float32)*5;c=np.ones_like(d)
            gp=root/'g.npz';np.savez(gp,extrinsics=ext,intrinsics=intr,depth=d,depth_conf=c)
            cj=root/'c.json';cj.write_text(json.dumps({'images':imgs,'checkpoint_sha256':'abc'*22}))
            out=geometry_select(pre,gp,cj,4);self.assertLessEqual(len(out['selected']),4);self.assertTrue(all(x['requires_dense_validation'] for x in out['selected']))
    def test_dual_anchor_reserves_front_calibrator_and_rear(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=root/'a.png';a.write_bytes(b'a');angles=[30,55,120,155];rows=[];imgs=[str(a.resolve())]
            for i,ang in enumerate(angles):
                q=root/f'c{i}.png';q.write_bytes(b'x');imgs.append(str(q.resolve()));rows.append({'image':str(q),'frame_index':i*10,'sharpness_raw':100,'match_fraction':.5,'appearance_score':.7})
            pre={'anchor':str(a),'selected':rows,'rejected':[]}
            n=len(imgs);ext=np.zeros((n,3,4),np.float32);ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1
            for i,ang in enumerate(angles,1):
                th=np.deg2rad(ang);R=np.array([[np.cos(th),0,np.sin(th)],[0,1,0],[-np.sin(th),0,np.cos(th)]],np.float32);ext[i,:,:3]=R;ext[i,:,3]=np.array([-.25*i,0,0],np.float32)
            intr=np.tile(np.eye(3,dtype=np.float32),(n,1,1));intr[:,0,0]=intr[:,1,1]=100
            d=np.ones((n,8,8),np.float32)*5;c=np.ones_like(d);np.savez(root/'g.npz',extrinsics=ext,intrinsics=intr,depth=d,depth_conf=c)
            (root/'c.json').write_text(json.dumps({'images':imgs,'checkpoint_sha256':'x'}))
            out=geometry_select(pre,root/'g.npz',root/'c.json',4,179,.25,dual_anchor=True,calibration_max_rotation=70,rear_min_rotation=105)
            roles=[x.get('selection_role') for x in out['selected']]
            self.assertIn('metric_scale_calibrator',roles);self.assertIn('rear_anchor_candidate',roles)

if __name__=='__main__':unittest.main()

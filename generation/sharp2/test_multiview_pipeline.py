import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from multiview_pipeline import export

class PipelineTests(unittest.TestCase):
    def test_auto_ba_falls_back_to_vggt_without_pycolmap(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);n=4;images=[]
            for i in range(n):
                p=r/f'v{i}.png';Image.new('RGB',(256,256),(30+i*20,50,70)).save(p);images.append(str(p.resolve()))
            ext=np.zeros((n,3,4),np.float32);ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1
            for i in range(n):ext[i,0,3]=-i*.2
            intr=np.tile(np.eye(3,dtype=np.float32),(n,1,1));intr[:,0,0]=intr[:,1,1]=200;intr[:,0,2]=intr[:,1,2]=128
            d=np.ones((n,256,256),np.float32)*5;c=np.ones_like(d);gp=r/'g.npz';np.savez(gp,extrinsics=ext,intrinsics=intr,depth=d,depth_conf=c)
            cj=r/'c.json';cj.write_text(json.dumps({'images':images,'intrinsics':intr.tolist(),'image_resolution':256,'mode':'balanced','preprocessed_hw':[256,256]}))
            edges=[]
            for k,(a,b) in enumerate([(0,1),(1,2),(2,3),(3,0)]):
                xs=np.linspace(-1,1,80);ys=np.linspace(-.8,.8,80);X=np.column_stack((xs,ys,np.ones(80)*5))
                def proj(i):
                    C=np.array([i*.2,0,0]);cam=X-C;return np.column_stack((200*cam[:,0]/cam[:,2]+128,200*cam[:,1]/cam[:,2]+128))
                dense=r/f'd{k}.npz';np.savez(dense,kpts_anchor=proj(a),kpts_candidate=proj(b),weights=np.ones(80),inlier=np.ones(80,np.uint8))
                report=r/f'r{k}.json';report.write_text(json.dumps({'accepted':True,'inliers':80,'inlier_ratio':1.0,'candidate_coverage':.2,'median_sampson_px':.1}))
                edges.append({'a':a,'b':b,'dense':str(dense),'report':str(report)})
            em=r/'edges.json';em.write_text(json.dumps({'images':images,'edges':edges}));out=r/'dataset'
            rep=export(gp,cj,em,out,run_ba='auto',max_seed_points=500)
            self.assertTrue(rep['graph']['ba_recommendation']['enabled'])
            self.assertFalse(rep['ba_runtime']['executed'])
            self.assertIn(rep['ba_runtime']['reason'],('pycolmap_unavailable','ba_failed_closed'))
            self.assertTrue((out/'sparse/0/cameras.txt').is_file());self.assertTrue((out/'sparse/0/points3D.ply').is_file())

if __name__=='__main__':unittest.main()

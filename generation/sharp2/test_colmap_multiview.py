import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from colmap_multiview import export_dataset,rotation_to_qvec,build_vggt_seed

class ExportTests(unittest.TestCase):
    def _fixture(self,root):
        images=[]
        for i in range(2):
            p=root/f'im{i}.png';Image.new('RGB',(256,256),(20+i*100,40,60)).save(p);images.append(str(p.resolve()))
        ext=np.zeros((2,3,4),np.float32);ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1;ext[1,0,3]=-1
        intr=np.tile(np.eye(3,dtype=np.float32),(2,1,1));intr[:,0,0]=intr[:,1,1]=200;intr[:,0,2]=intr[:,1,2]=128
        depth=np.ones((2,256,256),np.float32)*5;conf=np.ones_like(depth)
        gp=root/'vggt_geometry.npz';np.savez_compressed(gp,extrinsics=ext,intrinsics=intr,depth=depth,depth_conf=conf)
        cj=root/'vggt_cameras.json';cj.write_text(json.dumps({'images':images,'intrinsics':intr.tolist(),'image_resolution':256,'mode':'balanced','preprocessed_hw':[256,256],'checkpoint_sha256':'x'}))
        return gp,cj

    def test_identity_quaternion(self):
        self.assertTrue(np.allclose(rotation_to_qvec(np.eye(3)),[1,0,0,0]))

    def test_seed_is_bounded_and_spatial(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);gp,cj=self._fixture(r);seed=build_vggt_seed(gp,cj,max_points=500,confidence_quantile=.5)
            self.assertGreater(len(seed['points']),100);self.assertLessEqual(len(seed['points']),500)
            span=np.ptp(seed['points'],axis=0)
            self.assertGreater(span[0],1.0);self.assertGreater(span[1],1.0)

    def test_exports_native_colmap_for_lichtfeld(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);gp,cj=self._fixture(r);out=r/'dataset'
            rep=export_dataset(gp,cj,out,max_seed_points=1000,overwrite=False)
            self.assertEqual(len(rep['views']),2)
            self.assertTrue((out/'sparse/0/cameras.txt').is_file())
            self.assertTrue((out/'sparse/0/images.txt').is_file())
            self.assertTrue((out/'sparse/0/points3D.ply').is_file())
            self.assertFalse((out/'sparse/0/points3D.txt').exists())
            self.assertTrue(np.allclose(rep['views'][1]['camera_to_world'][0][3],1.0))
            txt=(out/'sparse/0/cameras.txt').read_text();self.assertIn('PINHOLE 256 256 200',txt)

    def test_exports_pairwise_tracks_when_graph_is_ba_ready(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td)
            n=4;images=[]
            for i in range(n):
                p=r/f"v{i}.png";Image.new('RGB',(256,256),(30+i*20,50,70)).save(p);images.append(str(p.resolve()))
            ext=np.zeros((n,3,4),np.float32);ext[:,0,0]=ext[:,1,1]=ext[:,2,2]=1
            for i in range(n):ext[i,0,3]=-i*.2
            intr=np.tile(np.eye(3,dtype=np.float32),(n,1,1));intr[:,0,0]=intr[:,1,1]=200;intr[:,0,2]=intr[:,1,2]=128
            depth=np.ones((n,256,256),np.float32)*5;conf=np.ones_like(depth);gp=r/'g.npz';np.savez(gp,extrinsics=ext,intrinsics=intr,depth=depth,depth_conf=conf)
            cj=r/'c.json';cj.write_text(json.dumps({'images':images,'intrinsics':intr.tolist(),'image_resolution':256,'mode':'balanced','preprocessed_hw':[256,256]}))
            edges=[]
            for k,(a,b) in enumerate([(0,1),(1,2),(2,3),(3,0)]):
                # points on z=5 projected into each translated camera
                xs=np.linspace(-1,1,80);ys=np.linspace(-.8,.8,80);X=np.column_stack((xs,ys,np.ones(80)*5))
                def proj(i):
                    C=np.array([i*.2,0,0]);cam=X-C;return np.column_stack((200*cam[:,0]/cam[:,2]+128,200*cam[:,1]/cam[:,2]+128))
                pa,pb=proj(a),proj(b);dense=r/f'd{k}.npz';np.savez(dense,kpts_anchor=pa,kpts_candidate=pb,weights=np.ones(80),inlier=np.ones(80,np.uint8))
                report=r/f'r{k}.json';report.write_text(json.dumps({'accepted':True,'inliers':80,'inlier_ratio':1.0,'candidate_coverage':.2,'median_sampson_px':.1}))
                edges.append({'a':a,'b':b,'dense':str(dense),'report':str(report)})
            gm=r/'edges.json';gm.write_text(json.dumps({'images':images,'edges':edges}));out=r/'dataset'
            rep=export_dataset(gp,cj,out,graph_manifest=gm,max_seed_points=500)
            self.assertTrue(rep['graph']['ba_recommendation']['enabled']);self.assertGreaterEqual(rep['ba_tracks']['count'],64)
            self.assertTrue((out/'sparse/0/points3D.txt').is_file());self.assertIn('POINT3D_ID',(out/'sparse/0/points3D.txt').read_text())

if __name__=='__main__':unittest.main()

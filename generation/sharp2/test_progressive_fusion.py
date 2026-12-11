import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from direct_gs import save
from progressive_fusion import run
from ply_audit import read_vertices
class T(unittest.TestCase):
    def test_base_locked_and_candidate_appended(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);base=r/'base.ply';cand=r/'cand.ply'
            xyz=np.array([[0,0,5]],np.float32);rgb=np.array([[100,100,100]],np.uint8);sc=np.array([[.05,.05,.01]],np.float32);q=np.array([[1,0,0,0]],np.float32);save(base,xyz,rgb,sc,q);save(cand,xyz,np.array([[200,0,0]],np.uint8),sc,q)
            d=np.ones((20,20),np.float32)*5;np.savez(r/'ad.npz',depth=d,focallength_px=20.);np.savez(r/'cd.npz',depth=d,focallength_px=20.)
            Image.fromarray(np.ones((20,20),np.uint8)*255).save(r/'am.png');Image.fromarray(np.ones((20,20),np.uint8)*255).save(r/'cm.png')
            np.savez(r/'roma.npz',candidate_confidence=np.ones((20,20),np.float32))
            (r/'rr.json').write_text(json.dumps({'accepted':True,'inlier_ratio':1.0}));(r/'ps.json').write_text(json.dumps({'accepted':True,'reprojection_inlier_ratio':1.0,'candidate_depth_consistency_ratio':1.0,'anchor_from_candidate_R':np.eye(3).tolist(),'anchor_from_candidate_t_m':[3,0,0]}))
            man={'base_ply':str(base),'anchor_depth_npz':str(r/'ad.npz'),'anchor_subject_mask':str(r/'am.png'),'candidates':[{'view_id':'v1','ply':str(cand),'depth_npz':str(r/'cd.npz'),'subject_mask':str(r/'cm.png'),'roma_dense':str(r/'roma.npz'),'roma_report':str(r/'rr.json'),'pose_scale':str(r/'ps.json')}]}
            (r/'m.json').write_text(json.dumps(man));rep=run(r/'m.json',r/'out',.2,True);self.assertEqual(rep['master_vertices'],2)
            b,_=read_vertices(base, mmap=False);o,_=read_vertices(r/'out'/'master.ply', mmap=False);self.assertEqual(len(o),2)
            for n in b.dtype.names:self.assertTrue(np.array_equal(b[n],o[:1][n]))
    def test_global_vggt_pose_support_is_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);base=r/'base.ply';cand=r/'cand.ply'
            xyz=np.array([[0,0,5]],np.float32);rgb=np.array([[100,100,100]],np.uint8);sc=np.array([[.05,.05,.01]],np.float32);q=np.array([[1,0,0,0]],np.float32);save(base,xyz,rgb,sc,q);save(cand,xyz,np.array([[0,200,0]],np.uint8),sc,q)
            d=np.ones((20,20),np.float32)*5;np.savez(r/'ad.npz',depth=d,focallength_px=20.);np.savez(r/'cd.npz',depth=d,focallength_px=20.)
            Image.fromarray(np.ones((20,20),np.uint8)*255).save(r/'am.png');Image.fromarray(np.ones((20,20),np.uint8)*255).save(r/'cm.png');np.savez(r/'roma.npz',candidate_confidence=np.ones((20,20),np.float32))
            (r/'rr.json').write_text(json.dumps({'accepted':True,'inlier_ratio':.9}));(r/'ps.json').write_text(json.dumps({'accepted':True,'vggt_global_support':.9,'candidate_depth_consistency_ratio':.9,'anchor_from_candidate_R':np.eye(3).tolist(),'anchor_from_candidate_t_m':[3,0,0]}))
            man={'base_ply':str(base),'anchor_depth_npz':str(r/'ad.npz'),'anchor_subject_mask':str(r/'am.png'),'candidates':[{'view_id':'rear','ply':str(cand),'depth_npz':str(r/'cd.npz'),'subject_mask':str(r/'cm.png'),'roma_dense':str(r/'roma.npz'),'roma_report':str(r/'rr.json'),'pose_scale':str(r/'ps.json')}]}
            (r/'m.json').write_text(json.dumps(man));rep=run(r/'m.json',r/'out',.2,True);self.assertEqual(rep['master_vertices'],2);self.assertGreater(rep['candidates'][0]['global_confidence'],0)

if __name__=='__main__':unittest.main()

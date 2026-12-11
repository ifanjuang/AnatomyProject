import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from synthetic_completion import resolve_video,job_assets,_borderline_roma,_load_back_anchor

class T(unittest.TestCase):
    def test_video_resolution_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);v=r/'x.mp4';v.write_bytes(b'v')
            g=r/'g.json';g.write_text(json.dumps({'artifacts':[{'local_path':str(v)}]}))
            self.assertEqual(resolve_video(generator_report=g),v.resolve())
            v2=r/'y.mp4';v2.write_bytes(b'v');g.write_text(json.dumps({'artifacts':[{'local_path':str(v)},{'local_path':str(v2)}]}))
            with self.assertRaises(ValueError):resolve_video(generator_report=g)
    def test_job_assets_prefers_scaled_npz_and_hd(self):
        with tempfile.TemporaryDirectory() as td:
            j=Path(td);(j/'cache').mkdir();(j/'NPZ').mkdir();(j/'PLY').mkdir()
            Image.new('RGB',(8,6)).save(j/'cache'/'000000.png');np.savez(j/'cache'/'000000.npz',depth=np.ones((6,8)),focallength_px=10)
            np.savez(j/'NPZ'/'000000.npz',depth=np.ones((6,8))*3,focallength_px=10);(j/'PLY'/'000000.ply').write_bytes(b'p')
            hd=j/'refined.ply';hd.write_bytes(b'h');(j/'hd_refinement.json').write_text(json.dumps({'status':'improved','output':str(hd)}))
            (j/'animation.json').write_text(json.dumps({'frames':[{'name':'000000'}],'metric_scale':2,'near':1,'far':9}))
            a=job_assets(j);self.assertEqual(a['depth_scale'],1.0);self.assertEqual(Path(a['depth_npz']),j/'NPZ'/'000000.npz');self.assertEqual(Path(a['ply']),hd);self.assertEqual(a['metric_scale'],2.)
    def test_borderline(self):
        self.assertTrue(_borderline_roma({'match_count':50,'inlier_ratio':.4,'candidate_coverage':.08}))
        self.assertFalse(_borderline_roma({'match_count':20,'inlier_ratio':.9,'candidate_coverage':.8}))
    def test_back_anchor_report_must_be_approved_and_validated(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);im=r/'rear.png';mask=r/'mask.png';Image.new('RGB',(8,8)).save(im);Image.new('L',(8,8),255).save(mask)
            val=r/'val.json';val.write_text(json.dumps({'accepted':True}));rep=r/'rep.json';rep.write_text(json.dumps({'approved':True,'status':'approved','validation':str(val),'generated_image':str(im),'generated_mask':str(mask)}))
            b=_load_back_anchor(rep);self.assertEqual(Path(b['image']),im.resolve())
            rep.write_text(json.dumps({'approved':False,'status':'rejected','validation':str(val),'generated_image':str(im),'generated_mask':str(mask)}))
            with self.assertRaises(ValueError):_load_back_anchor(rep)

if __name__=='__main__':unittest.main()

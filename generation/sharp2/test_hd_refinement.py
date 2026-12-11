import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from PIL import Image
from direct_gs import save
from pipeline import Cache
from ply_audit import read_vertices,columns
from refine_surface import reference,write_candidate,improves,optimize
from engine import validate_hd,run_hd_stage
from ui_state import Progress

class HDRefinementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.job=Path(self.tmp.name)
        (self.job/'cache').mkdir();(self.job/'PLY').mkdir();self.p=self.job/'PLY'/'000000.ply'
        save(self.p,np.array([[0,0,2],[1,0,2]],np.float32),np.array([[80,90,100],[120,130,140]],np.uint8),np.full((2,3),.1,np.float32),np.array([[1,0,0,0]]*2,np.float32))
        c=self.job/'cache';Image.fromarray(np.full((2,3,3),90,np.uint8)).save(c/'000000.png');Image.fromarray(np.full((4,6,3),100,np.uint8)).save(c/'000000.native.png')
        np.savez(c/'000000.npz',depth=np.array([[1,2,np.nan],[1,3,4]],np.float32))
        Cache(self.job).commit('cache',['000000.png','000000.native.png','000000.npz'])
        (self.job/'animation.json').write_text(json.dumps({'sampling':'surface','kind':'image','near':2,'far':6,'metric_scale':2,'frames':[{'name':'000000','width':3,'height':2,'focal_px':20}]}))
    def tearDown(self):self.tmp.cleanup()
    def test_native_reference_and_clip_mask(self):
        _,v,rgb,fg,bg,K,ds,ns=reference(self.job,'000000',0);del v
        self.assertEqual(rgb.shape,(4,6,3));self.assertEqual(ds,[3,2]);self.assertEqual(ns,[6,4]);self.assertEqual(fg.sum(),16);self.assertEqual(bg.sum(),4);self.assertEqual((~(fg|bg)).sum(),4)
        np.testing.assert_array_equal(K,[[40,0,3],[0,40,2],[0,0,1]])
    def test_cache_integrity(self):
        (self.job/'cache'/'000000.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'intact'):reference(self.job,'000000',0)
    def test_candidate_exact_geometry(self):
        orig=self.p.read_bytes(); out=self.job/'candidate.ply';write_candidate(self.p,out,np.full((2,3),.6),np.array([.8,.9]))
        a,_=read_vertices(self.p);b,_=read_vertices(out)
        for field in a.dtype.names:
            if field not in ('opacity','f_dc_0','f_dc_1','f_dc_2'):np.testing.assert_array_equal(a[field],b[field])
        np.testing.assert_allclose(1/(1+np.exp(-b['opacity'])),[.8,.9],atol=1e-6)
        del a,b
        self.assertEqual(self.p.read_bytes(),orig)
        with self.assertRaises(ValueError):write_candidate(self.p,out,np.full((2,3),.6))
    def test_color_only_keeps_opacity(self):
        out=self.job/'candidate.ply';write_candidate(self.p,out,np.full((2,3),.6));a,_=read_vertices(self.p);b,_=read_vertices(out);np.testing.assert_array_equal(a['opacity'],b['opacity']);del a,b
    def test_guard_rejects_lost_coverage_and_leaks(self):
        base=dict(objective=.2,foreground_mse=.1,foreground_mean_alpha=.9,opaque_fraction=.8,clipped_alpha_mse=.01)
        ok=dict(base,objective=.15,foreground_mse=.05)
        self.assertTrue(improves(ok,base,base))
        for key,value in [('foreground_mean_alpha',.8),('opaque_fraction',.7),('clipped_alpha_mse',.05),('foreground_mse',.12)]:self.assertFalse(improves(dict(ok,**{key:value}),base,base))
    def test_differentiable_loop_cpu(self):
        import torch
        # A tiny differentiable stand-in, not a gsplat test. 2 foreground pixels, 1 clipped pixel.
        initial=torch.tensor([[.2,.2,.2],[.4,.4,.4],[.3,.3,.3]]);op=torch.tensor([.7,.7,.2]);target=torch.tensor([[.6,.6,.6],[.6,.6,.6],[0.,0.,0.]]);fg=torch.tensor([True,True,False]);bg=~fg
        def render(c,o):return c*o[:,None],o
        calls=[];r=optimize(render,initial,op,target,fg,bg,'coverage',12,torch,lambda d,t:calls.append((d,t)))
        self.assertGreater(r['best_step'],0);self.assertLess(r['best']['objective'],r['baseline']['objective']);self.assertGreaterEqual(r['best']['foreground_mean_alpha'],r['baseline']['foreground_mean_alpha']-.005);self.assertLessEqual(r['best']['clipped_alpha_mse'],r['baseline']['clipped_alpha_mse']+.005)
        self.assertEqual(calls[0],(0,24));self.assertEqual(calls[-1],(24,24));self.assertTrue(torch.all((r['opacity']-op).abs()<=.150001))
    def test_hd_stage_failed_preserves_base(self):
        a=SimpleNamespace(input='x.png',quality='direct',formats='PLY',hd_mode='color',hd_steps=12,hd_max_mp=1.)
        validate_hd(a);original=self.p.read_bytes()
        with patch('engine.subprocess.run',return_value=SimpleNamespace(returncode=1)) as proc:run_hd_stage(a,self.job);proc.assert_called_once()
        self.assertEqual(json.loads((self.job/'hd_refinement.json').read_text())['status'],'failed');self.assertEqual(self.p.read_bytes(),original)
        a.quality='enhanced'
        with self.assertRaises(ValueError):validate_hd(a)
    def test_progress(self):
        p=Progress();self.assertTrue(p.update('SHARP2_PROGRESS={"phase":"refine","done":2,"total":4}'));self.assertEqual(p.percent,50);self.assertIn('iterations',p.label)

import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace,ModuleType
import unittest
from unittest.mock import patch
import numpy as np
import torch
from PIL import Image
from qualify_asset import (ROLES,STATUS,digest,read_manifest,grid_intrinsics,target_raster,
                           diagnostic_arrays,center_preview,json_safe,run)


def module(name,**attrs):
    m=ModuleType(name); m.__dict__.update(attrs); return m


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
        self.K=np.array([[4.,0,2],[0,4,2],[0,0,1.]])
        self.xy=np.array([(u,v) for v in range(5) for u in range(5)])
        self.surface=dict(source_grid_xy=self.xy,vertices=np.column_stack(((self.xy-2)*.5,np.full(25,2.))),semantic_label=np.ones(25,int),geometry_confidence=np.ones(25),alpha=np.ones(25))
        self.p=np.array([[0.,0,2],[0,0,3],[.5,0,2]],np.float32)
    def fixture(self):
        r=self.root
        Image.new('RGB',(5,5)).save(r/'image.png')
        np.savez(r/'geometry.npz',means=self.p,quats=np.tile([1.,0,0,0],(3,1)),scales=np.ones((3,3))*.01,opacities=np.ones(3),K=self.K,source_hw=[5,5])
        np.savez(r/'proxy.npz',body_surface=[[0.,0,2],[1,0,2],[0,1,2]],body_faces=[[0,1,2]])
        np.savez(r/'alignment.npz',pointmap_intrinsics=self.K)
        np.savez(r/'surface.npz',**self.surface)
        for k,m in [('proxy_meta',dict(schema='sphysics.physics_proxy.v1',scale=dict(global_scale_factor=1.))),('alignment_meta',dict(schema='sphysics.geometry_alignment.v1',source_size_hw=[5,5])),('surface_meta',dict(schema='sphysics.surface_mesh.v1',raster_size_hw=[5,5]))]:
            (r/(k+'.json')).write_text(json.dumps(m))
        files={k:dict(path=k+('.png' if k=='image' else '.json' if k.endswith('_meta') else '.npz')) for k in ROLES}
        for v in files.values(): v['sha256']=digest(r/v['path'])
        m=dict(schema='gs.qualify_input.v1',geometry_kind='native_npz',source_pixel_center=0,camera_local_meters=True,files=files,shared_source_image_sha256=files['image']['sha256'],policy=dict(clip_m=[.1,4],window_m=[1,3.5],max_grid_error_px=.1,calibration=dict(max_error_m=.03,max_reprojection_px=2),correspondence=dict(max_offset_m=.1,max_observed_error_m=.1)))
        p=r/'manifest.json'; p.write_text(json.dumps(m)); return p
    def test_hash_gate(self):
        p=self.fixture(); read_manifest(p)
        (self.root/'geometry.npz').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'hash mismatch'): read_manifest(p)
    def test_identity_gate(self):
        p=self.fixture(); m=json.loads(p.read_text()); m['shared_source_image_sha256']='bad'; p.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,'source-image'): read_manifest(p)
    def test_grid(self):
        K=grid_intrinsics(self.K,(5,5),(3,9)); np.testing.assert_array_equal(K,[[8,0,4],[0,2,1],[0,0,1]])
    def test_target_scale(self):
        z,c,g=target_raster(self.surface,(5,5),self.K,1.5,{1},max_grid_error_px=.1); np.testing.assert_array_equal(z,3); np.testing.assert_array_equal(c,1); np.testing.assert_array_equal(g,1)
    def test_target_reject(self):
        self.surface['vertices'][0,0]+=1.; self.surface['semantic_label'][1]=2
        z,c,g=target_raster(self.surface,(5,5),self.K,1,{1},max_grid_error_px=.1)
        self.assertTrue(np.isnan(z[0,:2]).all()); self.assertTrue((c[0,:2]==0).all()); self.assertTrue((g[0,:2]==0).all())
    def test_duplicate(self):
        self.surface['source_grid_xy'][1]=self.xy[0]
        with self.assertRaisesRegex(ValueError,'Duplicate'): target_raster(self.surface,(5,5),self.K,1,{1},max_grid_error_px=.1)
    def test_preview(self):
        a=dict(status_code=np.array([12,5,5]),admitted=np.array([True,False,False]))
        image=center_preview(self.p,self.K,(5,5),a)
        np.testing.assert_array_equal(image[2,2],[35,185,120]); np.testing.assert_array_equal(image[2,3],[230,175,70])
    def test_json(self):
        self.assertEqual(json_safe({1:np.inf,'x':np.int64(2)}),{'1':None,'x':2})
    def mocked_stages(self,accepted):
        calls=[]
        def geometry(p,q,s,a,K,hw): return SimpleNamespace(means=p,quats=q,scales=s,opacities=a,K=torch.as_tensor(K,dtype=torch.float32),source_hw=hw)
        def raster(*a,**kw): calls.append('render'); return None,np.ones((5,5))
        def decode(*a,**kw):
            return SimpleNamespace(**{k:np.ones((5,5)) for k in ('mean_m','std_m','thickness_std_m','combined_std_m','alpha','outside_fraction')},valid=np.ones((5,5),bool))
        def calibrate(*a,**kw): calls.append('calibrate'); return SimpleNamespace(accepted=accepted,mode='scale' if accepted else 'rejected',reports={'p90':np.inf if not accepted else 0},scale=1.,rotation=np.eye(3),translation=np.zeros(3))
        def associate(*a,**kw):
            calls.append('associate'); return SimpleNamespace(status=np.array(['body','shell','body']),centers_m=self.p,face_ids=np.array([0,-1,0]),barycentric=np.tile([1.,0,0],(3,1)),confidence=np.ones(3),counts=lambda:{'body':2,'shell':1})
        def compile_surface(*a,**kw): calls.append('compile'); return SimpleNamespace(owners=np.array([0,-1]))
        mods={
            'gs_input':module('gs_input',geometry=geometry,load_ply=None),
            'depth_refinement':module('depth_refinement',pixel_intrinsics=lambda K,*a:K,render_refined=raster,refined_decode=decode),
            'depth_evidence':module('depth_evidence',calibration_inputs=lambda e,c:(e.mean_m,c)),
            'gs_calibration':module('gs_calibration',calibrate=calibrate),
            'gs_correspondence':module('gs_correspondence',associate_proxy=associate),
            'surface_bridge':module('surface_bridge',compile_surface=compile_surface),
            'sphysics.workers.physics_proxy':module('sphysics.workers.physics_proxy',BODY_LABELS={1})}
        return mods,calls
    def test_accepted_chain(self):
        p=self.fixture(); mods,calls=self.mocked_stages(True)
        with patch.dict(sys.modules,mods): report=run(p,self.root/'out',rasterize=object())
        self.assertEqual(calls,['render','calibrate','associate','compile']); self.assertEqual(report['binding_count'],1)
        out=self.root/'out'; self.assertTrue((out/'binding_preview.png').is_file()); self.assertFalse(report['runtime_cache'])
        with np.load(out/'binding_diagnostics.npz') as a:
            self.assertEqual(a['status_code'].dtype,np.uint8); self.assertEqual(a['admitted'].tolist(),[True,False,False]); self.assertEqual(a['face_ids'].tolist(),[0,-1,-1])
        for k,v in report['output_sha256'].items(): self.assertEqual(digest(out/k),v)
    def test_rejected_chain(self):
        p=self.fixture(); mods,calls=self.mocked_stages(False)
        with patch.dict(sys.modules,mods): report=run(p,self.root/'out',rasterize=object())
        self.assertEqual(calls,['render','calibrate']); self.assertFalse(report['accepted']); self.assertFalse((self.root/'out'/'binding_diagnostics.npz').exists()); self.assertIsNone(json.loads((self.root/'out'/'report.json').read_text())['calibration']['p90'])
    def test_no_overwrite(self):
        p=self.fixture(); mods,calls=self.mocked_stages(True); out=self.root/'out'; out.mkdir(); (out/'sentinel').write_text('keep')
        with patch.dict(sys.modules,mods):
            with self.assertRaises(FileExistsError): run(p,out,rasterize=object())
        self.assertEqual((out/'sentinel').read_text(),'keep')
    def test_clip_gate(self):
        p=self.fixture(); m=json.loads(p.read_text()); m['policy']['clip_m']=[.1,2.5]; p.write_text(json.dumps(m)); mods,calls=self.mocked_stages(True)
        with patch.dict(sys.modules,mods):
            with self.assertRaisesRegex(ValueError,'Clipping'): run(p,self.root/'out',rasterize=object())
        self.assertFalse(calls)

if __name__=='__main__': unittest.main()

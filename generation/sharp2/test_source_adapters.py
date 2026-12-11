import json
import numpy as np
import pytest
from PIL import Image
from camera_contract import intrinsics
from metric_integrity import digest
from source_adapters import dp2_inverse_to_z,dp2_prediction,marigold_normals
from sapiens_guidance import prepare
from human_depth import load_guidance


def test_dp2_inverse_normalization():
    z=dp2_inverse_to_z(np.array([[.25,.5,0,np.nan,-1]],np.float32),800,1600)
    np.testing.assert_allclose(z[0,:2],[2,1]); assert np.isnan(z[0,2:]).all()
    np.testing.assert_allclose(dp2_inverse_to_z(np.array([.25],np.float32),400,800),[2])


def test_dp2_already_metric():
    d=np.array([[[2.,4.,np.inf]]],np.float32)
    z,f,r=dp2_prediction(dict(depth=d,focal_length_px=300.),(1,3),300.)
    np.testing.assert_array_equal(z,d[0]); assert f==300 and r['valid_fraction']==pytest.approx(2/3)
    with pytest.raises(RuntimeError,match='contract'): dp2_prediction(dict(depth=d,focal_length_px=300.),(1,3),400.)
    with pytest.raises(ValueError,match='Conflicting'): dp2_prediction(dict(depth=d,focal_length_px=300.,focallength_px=400.),(1,3))
    with pytest.raises(ValueError,match='raster'): dp2_prediction(dict(depth=d,focal_length_px=300.),(3,1))


def native_fixture(tmp_path,stage='canonical',**overrides):
    h,w=20,24; im=tmp_path/'rgb.png'; Image.new('RGB',(w,h)).save(im)
    k=intrinsics(40,(h,w)); y,x=np.indices((h,w)); p=np.stack([(x-k[0,2])/40,(y-k[1,2])/40,np.ones_like(x)],-1)*2
    raw=tmp_path/'raw.npz'; out=tmp_path/'out.npz'
    data=dict(points=(p*.4 if stage=='canonical' else p).astype(np.float32),alpha=np.ones((h,w),np.float32),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage=stage,model_id='facebook/sapiens2-pointmap-1b',model_revision='test_revision',image_sha256=digest(im))
    if stage=='canonical': data['predicted_scale']=.4
    data.update(overrides); np.savez(raw,**data); return raw,im,out,k


@pytest.mark.parametrize('stage',['canonical','metric_postprocessed'])
def test_sapiens_scale_and_engine_handoff(tmp_path,stage):
    raw,im,out,k=native_fixture(tmp_path,stage)
    prepare(raw,im,out,reference_K=k)
    with np.load(out) as d:
        np.testing.assert_allclose(d['depth'],2,rtol=1e-6)
        assert json.loads(d['source_contract'].item())['pointmap_stage']==stage
    result,report=load_guidance(out,im,np.full((20,24),2,np.float32),40)
    np.testing.assert_allclose(result,2); assert report['source_contract']['scale_status']=='model_estimated'
    with pytest.raises(ValueError,match='camera changed'): load_guidance(out,im,np.full((20,24),2,np.float32),50)


@pytest.mark.parametrize('stage,fields,match',[('canonical',{'predicted_scale':0},'scale'),('metric_postprocessed',{'predicted_scale':.4},'already applied'),('canonical',{'metres_per_unit':1},'must not')])
def test_sapiens_reject_ambiguous_scale(tmp_path,stage,fields,match):
    raw,im,out,k=native_fixture(tmp_path,stage,**fields)
    with pytest.raises(ValueError,match=match): prepare(raw,im,out,reference_K=k)
    assert not out.exists()


def test_sapiens_requires_camera(tmp_path):
    raw,im,out,k=native_fixture(tmp_path)
    with pytest.raises(ValueError,match='reference intrinsics'): prepare(raw,im,out)
    k[0,0]*=2; k[1,1]*=2
    with pytest.raises(ValueError,match='reprojection'): prepare(raw,im,out,reference_K=k)
    assert not out.exists()


def test_marigold_axes_and_uncertainty():
    n=np.array([[[0,0,1],[0,1,0],[0,0,0]]],np.float32)
    u=np.array([[[.1],[-1],[.3]]],np.float32)
    v,r=marigold_normals(n,u,(1,3)); np.testing.assert_array_equal(v[0,:2],[[0,0,-1],[0,-1,0]])
    assert np.isnan(v[0,2]).all() and np.isnan(r[0,1:]).all()
    assert r[0,0]==pytest.approx(.1)


def test_official_exporter_handoff(tmp_path):
    from types import SimpleNamespace
    from sapiens_hf_export import export_outputs
    raw,im,out,k=native_fixture(tmp_path)
    with np.load(raw) as d: points=d['points']; alpha=d['alpha']
    mask=tmp_path/'mask.npz'; np.savez(mask,alpha=alpha,image_sha256=digest(im))
    native=SimpleNamespace(pointmaps=np.moveaxis(points,-1,0)[None],scales=np.array([[.4]]))
    class Processor:
        calls=0
        def post_process_pointmap_estimation(self,outputs,*,source_sizes,target_sizes):
            self.calls+=1
            assert source_sizes==target_sizes==[(20,24)]
            return [{'pointmap':outputs.pointmaps[0]/outputs.scales.item()}]
    proc=Processor(); raw2=tmp_path/'native.npz'
    export_outputs(proc,native,im,mask,raw2,np.eye(3),'model','revision')
    assert proc.calls==1
    prepare(raw2,im,out,reference_K=k)
    with np.load(out) as d:
        np.testing.assert_allclose(d['depth'],2,rtol=1e-6)
        contract=json.loads(d['source_contract'].item()); assert contract['raw_inference_hw']==[20,24]
        assert contract['upstream_scale_divisor_applied']==.4


def test_litecalib_candidate_not_override(tmp_path):
    from camera_candidate import candidate_report
    raw,im,out,k=native_fixture(tmp_path)
    class Calib:
        image_size=(20,24)
        cam_id='pinhole'
        def to_opencv(self): return k,np.zeros(5)
    c=Calib(); r=candidate_report(c,im,'vitb','test',50)
    assert r['candidate_focal_px']==40 and r['manual_focal_px']==50 and not r['auto_applied']
    assert r['relative_focal_disagreement']==pytest.approx(-.2)
    assert r['intrinsics']==k.tolist()
    k[0,2]+=3
    assert candidate_report(c,im,'vitb','test')['candidate_focal_px'] is None
    c.cam_id='radial:1'
    assert candidate_report(c,im,'vitb','test')['candidate_focal_px'] is None

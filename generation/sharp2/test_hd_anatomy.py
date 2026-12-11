import json
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image
from camera_resolver import frame_camera
from hd_context import prepare,load
from hd_evidence import normal_arrays
from metric_integrity import digest
from pipeline import Cache
from qualify_hd_anatomy import run
from test_spatial_grade_audit import sealed_job


def fixture(tmp):
    job,_,f,w,h=sealed_job(tmp); cache=job/'cache'
    Image.fromarray(np.zeros((h*2,w*2,3),np.uint8)).save(cache/'000000.native.png')
    (cache/'depth_manifest.json').write_text(json.dumps({'frames':[{'name':'000000','camera_context':frame_camera((h*2,w*2),(h,w),f,'manual_px')}]}))
    Cache(job).commit('cache',['000000.png','000000.npz','000000.native.png','depth_manifest.json'])
    return job,f,w,h


def test_hd_source_and_camera(tmp_path):
    job,f,w,h=fixture(tmp_path);out=tmp_path/'hd';r=prepare(job,out,0)
    assert r['target_hw']==[h*2,w*2] and r['input_resolution_increased']
    _,_,k=load(out);assert k[0,0]==2*f and k[0,2]==w-.5
    assert r['processed_to_hd'][0]==[2.,0.,.5]
    with pytest.raises(ValueError,match='outside'):prepare(job,job/'bad',0)
    (out/'rgb.png').write_bytes(b'tampered')
    with pytest.raises(ValueError,match='digest'):load(out)


def test_unsealed_native_refused(tmp_path):
    job,_,_,_=fixture(tmp_path);cache=job/'cache'
    Cache(job).commit('cache',['000000.png','000000.npz','depth_manifest.json'])
    with pytest.raises(ValueError,match='not sealed'):prepare(job,tmp_path/'hd',0)


def test_native_rgb_mismatch(tmp_path):
    job,_,w,h=fixture(tmp_path);cache=job/'cache'
    Image.fromarray(np.full((h*2,w*2,3),255,np.uint8)).save(cache/'000000.native.png')
    Cache(job).commit('cache',['000000.png','000000.npz','000000.native.png','depth_manifest.json'])
    with pytest.raises(ValueError,match='does not reproduce'):prepare(job,tmp_path/'hd',0)


def test_normal_postprocessing():
    class Processor:
        def post_process_normal_estimation(self,outputs,**kw):
            assert kw==dict(source_sizes=[(8,10)],target_sizes=[(8,10)])
            a=np.zeros((3,8,10),np.float32);a[2]=1;a[:,0,0]=0
            return [{'normals':a}]
    out=SimpleNamespace(normals=np.zeros((1,3,4,5),np.float32));n,hw=normal_arrays(Processor(),out,(8,10),np.diag([1,-1,-1]))
    assert hw==(4,5) and n[1,1,2]==-1 and np.isnan(n[0,0]).all()
    with pytest.raises(ValueError,match='axes'):normal_arrays(Processor(),out,(8,10),np.ones((3,3)))


def test_hd_qualification_roundtrip(tmp_path):
    job,_,_,_=fixture(tmp_path);folder=tmp_path/'hd';prepare(job,folder,0);r,image,k=load(folder);h,w=r['target_hw']; y,x=np.indices((h,w));z=(2+.001*x).astype(np.float32)
    pts=np.stack(((x-k[0,2])*z/k[0,0],(y-k[1,2])*z/k[1,1],z),axis=-1).astype(np.float32)
    sha=digest(image);ctx=digest(folder/'context.json'); raw=tmp_path/'raw.npz';dp=tmp_path/'dp.npz'
    np.savez(raw,points=pts,alpha=np.ones_like(z),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=1.,model_id='synthetic',model_revision='synthetic',image_sha256=sha,raw_inference_hw=[h,w])
    fields=dict(depth=z*1.1,focal_px=k[0,0],reference_intrinsics=k,representation='camera_z_m',image_sha256=sha,context_sha256=ctx)
    np.savez(dp,**fields); report=run(folder,dp,raw,tmp_path/'result')
    assert report['status']=='diagnostic_complete' and not report['geometry_published']
    assert report['variants']['unconstrained']['normal_gate']=='not_supplied_diagnostic_only'
    with np.load(tmp_path/'result/unconstrained/maps.npz') as data:np.testing.assert_allclose(data['sapiens_unscaled'],z,rtol=1e-5)
    both=run(folder,dp,raw,tmp_path/'both',mode='both')
    assert set(both['variants'])=={'legacy_unconstrained','subject_relative_unconstrained'}
    assert both['variants']['subject_relative_unconstrained']['detail_mode']=='subject_relative'
    fields['reference_intrinsics']=k*2;np.savez(dp,**fields)
    with pytest.raises(ValueError,match='contract mismatch'):run(folder,dp,raw,tmp_path/'rejected')

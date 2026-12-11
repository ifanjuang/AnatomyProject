import numpy as np
import pytest
from mhr_evidence import prediction,raster_envelope,compare_visible
from camera_contract import intrinsics


def fixture():
    k=intrinsics(10.,(11,11));v=np.array([[-1,-1,0],[1,-1,0],[0,1,0]],float);j=np.tile(v,(3,1));t=np.array([0.,0.,4.]);uv=(j+t)@k.T;uv=uv[:,:2]/uv[:,2:];return dict(pred_vertices=v,pred_keypoints_3d=j,pred_keypoints_2d=uv,pred_cam_t=t,focal_length=10.),np.array([[0,1,2]]),k


def test_prediction():
    o,f,k=fixture();r=prediction(o,f,k);assert np.all(r['vertices'][:,2]==4);assert r['image_projection_max_px']<1e-7


@pytest.mark.parametrize('bad',['focal_length','pred_keypoints_2d','pred_cam_t'])
def test_reject(bad):
    o,f,k=fixture();o[bad]=o[bad]+100
    with pytest.raises(ValueError):prediction(o,f,k)


def test_envelope():
    o,f,k=fixture();v=prediction(o,f,k)['vertices'];a,b=raster_envelope(np.concatenate([v,v*2]),np.concatenate([f,f+3]),k,(11,11));assert a[5,5]==4 and b[5,5]==8;assert np.isnan(a[0,0]);assert np.isnan(b[0,0])


def test_perspective_correct():
    k=intrinsics(1.,(5,5));v=np.array([[-2,-2,1],[4,-4,2],[-8,8,4]],float);a,b=raster_envelope(v,np.array([[0,1,2]]),k,(5,5));assert a[1,1]==pytest.approx(1/(.5+.25/2+.25/4));assert a[1,1]==b[1,1]


def test_relative_only():
    a=np.ones((16,16))*2;b=a*1.5;r=compare_visible(a,b,np.ones_like(a,dtype=bool));assert r['relative_scale']==pytest.approx(1.5);assert r['p95_abs_log_residual']<1e-12;assert not r['metric_validated']


def test_budget():
    o,f,k=fixture();v=prediction(o,f,k)['vertices']
    with pytest.raises(ValueError,match='budget'):raster_envelope(v,f,k,(11,11),max_work=1)


def test_read_only_mhr_job(tmp_path):
    from test_spatial_grade_audit import sealed_job
    from audit_mhr_evidence import run
    from sam3d_body_export import REVISION
    from metric_integrity import digest
    from PIL import Image
    job,ply,f,w,h=sealed_job(tmp_path);image=job/'cache/000000.png';mask=tmp_path/'mask.png';Image.fromarray(np.full((h,w),255,np.uint8)).save(mask)
    k=intrinsics(f,(h,w));k[:2,2]+=.5
    raw=tmp_path/'mhr.npz';v=np.array([[-1,-1,2.],[1,-1,2.],[0,1,2.]])
    fields=dict(schema='sharp2.mhr_evidence/1',source_revision=REVISION,image_sha256=digest(image),mask_sha256=digest(mask),image_hw=[h,w],K_native=k,vertices=v,faces=np.array([[0,1,2]]),image_projection_max_px=0.)
    np.savez(raw,**fields);hashes=[digest(x) for x in (ply,image,raw,mask)]
    report=run(job,raw,mask,tmp_path/'audit');assert report['dp2']['overlap']>=128;assert not report['geometry_published'];assert hashes==[digest(x) for x in (ply,image,raw,mask)]
    fields['K_native']=k*2;np.savez(raw,**fields)
    with pytest.raises(ValueError,match='camera mismatch'):run(job,raw,mask,tmp_path/'bad')

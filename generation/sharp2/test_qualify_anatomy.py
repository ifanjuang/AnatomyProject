import numpy as np
import pytest
from camera_contract import intrinsics
from metric_integrity import digest
from qualify_anatomy import run
from test_spatial_grade_audit import sealed_job


def source(job,raw,h,w,f):
    k=intrinsics(f,(h,w));y,x=np.indices((h,w));z=2+.001*x
    pts=np.stack(((x-k[0,2])*z/f,(y-k[1,2])*z/f,z),axis=-1).astype(np.float32)
    np.savez(raw,points=pts,alpha=np.ones((h,w),np.float32),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=1.,model_id='synthetic',model_revision='synthetic',image_sha256=digest(job/'cache/000000.png'))


def test_qualification(tmp_path):
    job,_,f,w,h=sealed_job(tmp_path);raw=tmp_path/'raw.npz';source(job,raw,h,w,f)
    report=run(job,raw,tmp_path/'results')
    assert report['status']=='diagnostic_complete';assert not report['geometry_published'];assert (tmp_path/'results/anatomy/maps.npz').exists()
    with pytest.raises(ValueError,match='new report'):run(job,raw,tmp_path/'results')


def test_camera_rejection(tmp_path):
    job,_,f,w,h=sealed_job(tmp_path);raw=tmp_path/'raw.npz';source(job,raw,h,w,f*1.7)
    report=run(job,raw,tmp_path/'results');assert report['status']=='camera_rejected';assert not (tmp_path/'results/prepared.npz').exists();assert not (tmp_path/'results/anatomy').exists()

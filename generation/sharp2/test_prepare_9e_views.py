import json
import numpy as np
import pytest
from PIL import Image
from test_hd_anatomy import fixture
from metric_integrity import digest
from prepare_9e_views import verify_job_image,run
from qualify_real_binding import inventory


def sample(tmp_path):
    job,f,w,h=fixture(tmp_path);folder=tmp_path/'inputs';folder.mkdir();image=folder/'photo.png';Image.fromarray(np.zeros((h*2,w*2,3),np.uint8)).save(image)
    a=json.loads((job/'animation.json').read_text());a['source']=str(image);cam=json.loads((job/'cache'/'depth_manifest.json').read_text())['frames'][0]['camera_context'];cam['request']={'value':0.,'ignore_focal_metadata':True};cam['focal_source']='dp2_estimated';a['frames'][0]['camera_context']=cam;(job/'animation.json').write_text(json.dumps(a))
    return job,image


def test_prepare_exact_job(tmp_path):
    job,image=sample(tmp_path);r=verify_job_image(job,image);assert r['focal_source']=='dp2_estimated'
    out=tmp_path/'inventory';inventory({'single':[image]},[job],out)
    r=run(out/'inventory.json',['single'],tmp_path/'prepare');assert r['status']=='contexts_ready';assert r['views']['single_001']['status']=='context_ready'
    Image.new('RGB',(100,100),'red').save(image)
    with pytest.raises(ValueError,match='RGB differs'):verify_job_image(job,image)


def test_no_reusable_job_no_creation(tmp_path):
    job,image=sample(tmp_path);out=tmp_path/'inventory';inventory({'single':[image]},[],out)
    r=run(out/'inventory.json',['single'],tmp_path/'prepare');assert r['status']=='partial_or_blocked';assert r['views']['single_001']['status']=='no_reusable_job'


def test_fixed_focal_job_and_seal(tmp_path):
    job,image=sample(tmp_path)
    a=json.loads((job/'animation.json').read_text());c=a['frames'][0]['camera_context'];f=c['native_intrinsics_assumed'][0][0]
    with pytest.raises(ValueError,match='calibrated camera policy'):verify_job_image(job,image,focal_px=f)
    c['focal_source']='manual_px';c['request']={'value':f,'unit':'px','ignore_focal_metadata':True};(job/'animation.json').write_text(json.dumps(a))
    assert verify_job_image(job,image,focal_px=f)['focal_source']=='manual_px'
    with pytest.raises(ValueError,match='native focal differs'):verify_job_image(job,image,focal_px=f*1.1)
    out=tmp_path/'inventory';inventory({'single':[image]},[job],out)
    r=run(out/'inventory.json',['single'],tmp_path/'fixed',fixed_focals={'single_001':f})
    assert r['status']=='contexts_ready'
    assert r['views']['single_001']['requested_fixed_native_focal_px']==f
    r=run(out/'inventory.json',['single'],tmp_path/'bad',fixed_focals={'single_001':f*1.1},explicit_jobs={'single_001':job})
    assert r['status']=='partial_or_blocked'


def test_fixed_focal_command(tmp_path):
    from prepare_9e_views import r0_command
    cmd=r0_command(tmp_path/'photo.jpg',tmp_path,9310.)
    assert cmd[-4:]==['--focal','9310.0','--focal-unit','px']
    assert '--ignore-focal-metadata' in cmd
    assert '--focal' not in r0_command(tmp_path/'photo.jpg',tmp_path)
    with pytest.raises(ValueError,match='invalid fixed focal'):r0_command(tmp_path/'photo.jpg',tmp_path,float('nan'))


def test_fixed_focal_validation(tmp_path):
    job,image=sample(tmp_path);out=tmp_path/'inventory';inventory({'single':[image]},[job],out)
    with pytest.raises(ValueError,match='unknown fixed focal view'):run(out/'inventory.json',['single'],tmp_path/'bad',fixed_focals={'other':9310.})
    with pytest.raises(ValueError,match='invalid fixed focal'):run(out/'inventory.json',['single'],tmp_path/'bad',fixed_focals={'single_001':0.})


def test_fixed_focal_checks_sealed_camera_not_only_animation(tmp_path):
    job,image=sample(tmp_path)
    a=json.loads((job/'animation.json').read_text());c=a['frames'][0]['camera_context'];f=c['native_intrinsics_assumed'][0][0]*1.1
    c['focal_source']='manual_px';c['request']={'value':f,'unit':'px','ignore_focal_metadata':True};c['native_intrinsics_assumed'][0][0]=f;(job/'animation.json').write_text(json.dumps(a))
    out=tmp_path/'inventory';inventory({'single':[image]},[job],out)
    r=run(out/'inventory.json',['single'],tmp_path/'fixed',fixed_focals={'single_001':f},explicit_jobs={'single_001':job})
    assert r['status']=='partial_or_blocked'
    assert 'sealed native focal differs' in r['views']['single_001']['error']

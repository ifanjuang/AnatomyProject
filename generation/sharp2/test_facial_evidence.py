import json
import numpy as np
import pytest
from PIL import Image
from facial_evidence import read_realdenseface, read_pixel3dmm, crop_transform, run, vertical_fov
from test_hd_anatomy import fixture
from hd_context import prepare,load


def rdf(path, hw=(64,80), **kw):
    fields=dict(identity=np.zeros(300,np.float32),x=np.zeros(118,np.float32),
                camera_rot=np.zeros(3,np.float32),camera_pos=np.zeros(3,np.float32),
                camera_fov_y=np.float32(40),image_height=hw[0],image_width=hw[1],num_expressions=100)
    fields.update(kw);np.savez(path,**fields)


def maps(tmp):
    uv=np.zeros((512,512,3),np.uint8);uv[...,0]=64;uv[...,1]=192
    normal=np.full_like(uv,127);normal[...,2]=255
    mask=np.full((512,512),255,np.uint8);mask[:2]=0
    normal[100,100]=127
    paths=[tmp/f'{k}.png' for k in ('uv','normal','mask')]
    for p,a in zip(paths,[uv,normal,mask]):Image.fromarray(a).save(p)
    return paths


def test_rdf_preserves_parameters(tmp_path):
    p=tmp_path/'raw.npz';rdf(p);a,r=read_realdenseface(p,(64,80))
    assert a['x'].shape==(118,) and a['identity'].shape==(300,)
    assert not r['camera_replayed'] and r['native_fov_y_deg']==40

@pytest.mark.parametrize('bad',[dict(identity=np.zeros(299,np.float32)),dict(x=np.zeros(118)),dict(x=np.zeros(68,np.float32)),dict(num_expressions=99),dict(camera_fov_y=np.float32(180)),dict(camera_fov_y=np.float32(np.inf)),dict(image_width=81),dict(camera_rot=np.ones((4,4),np.float32)),dict(camera_pos=np.array([0,np.nan,0],np.float32))])
def test_invalid_rdf(tmp_path,bad):
    # Float64 is accepted; use integer vector to exercise dtype guard.
    if 'x' in bad and bad['x'].dtype==np.float64:bad={'x':np.zeros(118,np.int32)}
    p=tmp_path/'raw.npz';rdf(p,**bad)
    with pytest.raises(ValueError):read_realdenseface(p,(64,80))


def test_nan_fov_unknown(tmp_path):
    p=tmp_path/'raw.npz';rdf(p,camera_fov_y=np.float32(np.nan));assert read_realdenseface(p,(64,80))[1]['native_fov_y_deg'] is None


def test_png_decode(tmp_path):
    a,r=read_pixel3dmm(*maps(tmp_path),(512,512),(0,0,512,512))
    np.testing.assert_allclose(a['normal_flame_encoded_frame'][10,10],[0,0,1],atol=.006)
    np.testing.assert_allclose(a['uv_prediction_signed'][10,10],np.array([64,192])/127.5-1,atol=1e-6)
    assert not a['normal_support'][100,100] and not a['uv_support'][0,0]
    assert not r['normal_camera_qualified'] and r['uv_supported']==512*510


def test_padding_and_pixel_centers(tmp_path):
    a,r=read_pixel3dmm(*maps(tmp_path),(256,256),(-128,-128,512,512))
    assert a['uv_support'].sum()==256**2 and not a['uv_support'][0,300]
    np.testing.assert_allclose(crop_transform((100,100),(10,20,64,64)),[[8,0,-76.5],[0,8,-156.5],[0,0,1]])


def test_bad_mask(tmp_path):
    p=maps(tmp_path);Image.fromarray(np.full((512,512),128,np.uint8)).save(p[-1])
    with pytest.raises(ValueError,match='binary'):read_pixel3dmm(*p,(512,512),(0,0,512,512))


def test_context_and_exclusive_output(tmp_path):
    job,*_=fixture(tmp_path);c=tmp_path/'hd';prepare(job,c,0);r,_,k=load(c)
    p=tmp_path/'raw.npz';rdf(p,tuple(r['target_hw']));o=tmp_path/'out.npz'
    args=(c,o,'realdenseface','a'*40,'b'*64,'c'*64,[p])
    result=run(*args);assert not result['geometry_published'] and not result['camera_replaced']
    np.testing.assert_array_equal(result['sharp2_K'],k)
    with np.load(o,allow_pickle=False) as d:assert json.loads(d['report_json'].item())==result
    with pytest.raises(ValueError,match='new output'):run(*args)
    (c/'rgb.png').write_bytes(b'tampered')
    with pytest.raises(ValueError,match='digest'):run(c,tmp_path/'new.npz',*args[2:])


def test_pixel3dmm_context(tmp_path):
    job,*_=fixture(tmp_path);c=tmp_path/'hd';prepare(job,c,0);r,_,k=load(c);h,w=r['target_hw']
    o=tmp_path/'out.npz';report=run(c,o,'pixel3dmm','a'*40,'b'*64,'c'*64,maps(tmp_path),(0,0,w,h))
    np.testing.assert_allclose(report['sharp2_K_prediction'],crop_transform((h,w),(0,0,w,h))@k)
    assert report['association']=='operator_declared_not_inference_attested'


def test_vertical_fov_telephoto_and_offcenter():
    k=np.array([[1000,0,49.5],[0,1000,49.5],[0,0,1.]])
    assert np.isclose(vertical_fov(k,100),np.degrees(2*np.arctan(.05)))
    k[1,2]=0
    assert np.isclose(vertical_fov(k,100),np.degrees(np.arctan(.0995)+np.arctan(.0005)))

def test_no_write_to_producer(tmp_path):
    job,*_=fixture(tmp_path);c=tmp_path/'hd';prepare(job,c,0);r,_,_=load(c)
    p=tmp_path/'raw.npz';rdf(p,tuple(r['target_hw']))
    with pytest.raises(ValueError,match='producer'):run(c,job/'new.npz','realdenseface','a'*40,'b'*64,'c'*64,[p])

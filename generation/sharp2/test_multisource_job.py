import json
import numpy as np
import pytest
import torch
from camera_contract import intrinsics
from metric_integrity import digest
from multisource_job import run, transport_support
from test_enhanced_topology import fixture


def raw_source(job,path,kind,*,bad_camera=False):
    h=w=96;K=intrinsics(180,(h,w));y,x=np.indices((h,w));z=np.full((h,w),2,np.float32);z[24:72,24:72]*=1.04
    k=K.copy()
    if bad_camera:k[0,0]*=1.2
    points=np.stack(((x-k[0,2])/k[0,0]*z,(y-k[1,2])/k[1,1]*z,z),axis=-1).astype(np.float32)
    common=dict(image_sha256=digest(job/'cache/000000.png'),model_id=kind+'-fixture',model_revision='fixture')
    if kind=='moge':
        nk=np.diag([1/w,1/h,1.])@np.array([[1,0,.5],[0,1,.5],[0,0,1.]])@k
        np.savez(path,**common,depth=z,points=points,mask=np.ones_like(z,dtype=bool),intrinsics=nk,metric_checkpoint=True)
    else:
        np.savez(path,**common,points=points,alpha=np.ones_like(z),axes=np.eye(3),rgb_to_map=[[1,0,0],[0,1,0]],convention='sapiens2_hf_xyz_explicit',pointmap_stage='metric_postprocessed')
    return path


def test_real_adapter_to_solver(tmp_path):
    j,p,s=fixture(tmp_path);before=digest(p);a=raw_source(j,tmp_path/'s.npz','sapiens');b=raw_source(j,tmp_path/'m.npz','moge')
    o=tmp_path/'report';r=run(j,o,sapiens=a,moge=b,device='cpu')
    assert r['status']=='diagnostic' and r['solver']['guidance_applied'] and len(r['sources'])==2
    with np.load(o/'evidence.npz') as e:
        assert e['source_count'][40,40]==2 and e['candidate'][40,40]>2
    assert digest(p)==before and not list(o.rglob('*.ply'))
    assert json.loads((o/'report.json').read_text())['input_sha256']['ply']==before
    with pytest.raises(FileExistsError):run(j,o,sapiens=a,device='cpu')


def test_camera_mismatch_and_input_digest(tmp_path):
    j,p,s=fixture(tmp_path);a=raw_source(j,tmp_path/'m.npz','moge',bad_camera=True)
    with pytest.raises(ValueError,match='camera differs'):run(j,tmp_path/'bad',moge=a,device='cpu')
    assert json.loads((tmp_path/'bad/report.json').read_text())['status']=='failed'
    assert not list((tmp_path/'bad').rglob('*.ply'))
    a=raw_source(j,tmp_path/'ok.npz','moge');p.write_bytes(p.read_bytes()+b'x')
    with pytest.raises(ValueError):run(j,tmp_path/'tampered',moge=a,device='cpu')


def test_cut_erosion_keeps_partial_support():
    w=torch.ones(5,5);w[0,0]=.8
    x=torch.ones(5,4,dtype=torch.bool);x[:,2]=False;y=torch.ones(4,5,dtype=torch.bool)
    a=transport_support(dict(weight=w,edge_x=x,edge_y=y))
    assert (a[:,2:4]==0).all() and a[0,0]==.8 and w[1,2]==1


def test_transport_rolls_back_without_gain(tmp_path):
    j,p,s=fixture(tmp_path);a=raw_source(j,tmp_path/'s.npz','sapiens');before=digest(p)
    def render(p,q,s,o,c,V,K,w,h,**kw):
        r=torch.ones((1,h,w,4));r[...,:3]=.25;r[...,3]=2
        return r,torch.ones((1,h,w,1)),{}
    r=run(j,tmp_path/'r',sapiens=a,device='cpu',transport=True,backend=render)
    assert r['status']=='rollback' and r['output'] is None and digest(p)==before
    assert not list((tmp_path/'r').rglob('*.ply'))


def test_report_not_inside_source(tmp_path):
    j,p,s=fixture(tmp_path);a=raw_source(j,tmp_path/'s.npz','sapiens')
    with pytest.raises(ValueError,match='outside'):run(j,j/'report',sapiens=a,device='cpu')


def test_accepted_candidate_preserves_row_attributes(tmp_path):
    from enhanced_ply import inspect
    j,p,s=fixture(tmp_path);a=raw_source(j,tmp_path/'s.npz','sapiens');before=digest(p)
    # This injected deterministic raster checks the real transport and export
    # mechanics, not photometric improvement on a native GPU or real image.
    def render(p,q,s,o,c,V,K,w,h,**kw):
        r=torch.ones((1,h,w,4));r[...,:3]=.25;r[...,3]=2;r[:,24:72,24:72,3]=p[0,2]
        return r,torch.ones((1,h,w,1)),{}
    r=run(j,tmp_path/'r',sapiens=a,device='cpu',transport=True,backend=render)
    assert r['status']=='accepted_single_view_candidate',r
    v,_=inspect(p,180,96,96);new,_=inspect(r['output'],180,96,96)
    assert len(v)==len(new) and new['z'][0]>v['z'][0]
    for key in ('f_dc_0','f_dc_1','f_dc_2','opacity'):
        np.testing.assert_array_equal(v[key],new[key])
    assert digest(p)==before and digest(r['output'])==r['output_sha256']

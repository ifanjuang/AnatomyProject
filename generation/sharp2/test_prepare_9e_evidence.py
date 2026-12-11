import json
from argparse import Namespace
from types import SimpleNamespace
from pathlib import Path
import math
import numpy as np
import pytest
from test_prepare_9e_binding import context
from metric_integrity import digest
from prepare_9e_evidence import cases,run,check_context,fov_y,command


def prepared(tmp_path):
    job,ctx,r,image,K=context(tmp_path)
    originals=tmp_path/'originals';originals.mkdir();original=originals/'photo.png';original.write_bytes(image.read_bytes())
    folder=tmp_path/'prepared';folder.mkdir();p=folder/'prepared-views.json'
    row=dict(status='context_ready',context=str(ctx),context_sha256=digest(ctx/'context.json'),rgb_sha256=digest(image),job=str(job),frame=r['frame'],target_hw=r['target_hw'],K=K.tolist(),image=str(original),source_sha256=digest(original))
    d=dict(schema='sharp2.9e.prepared_views/1',inventory_sha256='a'*64,views={'v1':row})
    p.write_text(json.dumps(d));return p,row


def args(tmp_path,p,**kw):
    d=dict(prepared=[('physical',str(p))],case=[],stage='dp2',output=str(tmp_path/'batch'),run=False,depth_model='l',mask_revision=None,normal_revision=None,normal_model='facebook/sapiens2-normal-1b',normal_axes=None,allow_download=False,rdf_repo=None,rdf_python=None)
    d.update(kw);return Namespace(**d)


def test_plan_keeps_source_and_lock(tmp_path):
    p,row=prepared(tmp_path);a=args(tmp_path,p)
    def no_run(*a,**kw):raise AssertionError('plan started inference')
    result=run(a,execute=no_run);e=result['cases']['physical:v1'];assert result['status']=='complete' and e['status']=='planned' and not result['F_ready']
    assert e['command'][-2:]==['--model','l'] and e['focal_px']==row['K'][0][0]
    assert check_context(row)[0]==Path(row['context'])


def test_distinct_hypotheses(tmp_path):
    p,row=prepared(tmp_path);r,_=cases([('physical',p),('auto',p)]);assert set(r)=={'physical:v1','auto:v1'}
    with pytest.raises(ValueError,match='duplicate case set'):cases([('physical',p),('PHYSICAL',p)])
    with pytest.raises(ValueError,match='unknown'):cases([('physical',p)],['auto:v1'])


def test_tamper_source_blocks(tmp_path):
    p,row=prepared(tmp_path);Path(row['image']).write_bytes(b'changed');r=run(args(tmp_path,p));assert r['status']=='partial_or_blocked' and 'original image changed' in r['cases']['physical:v1']['error']


def test_missing_revision_blocks(tmp_path):
    p,_=prepared(tmp_path);r=run(args(tmp_path,p,stage='mask'));assert 'revision' in r['cases']['physical:v1']['error']


def test_worker_success_seal(tmp_path):
    p,row=prepared(tmp_path);a=args(tmp_path,p,run=True)
    def mock(cmd,**kw):
        dest=Path(cmd[cmd.index('--output')+1]);dest.mkdir();f=dest/'evidence.npz'
        np.savez(f,image_sha256=row['rgb_sha256'],context_sha256=row['context_sha256'],reference_intrinsics=row['K'],depth=np.ones(row['target_hw'],np.float32),representation='camera_z_m')
        (dest/'report.json').write_text(json.dumps(dict(schema='sharp2.hd_evidence/1',mode='dp2',model='depthpro2-l',target_hw=row['target_hw'],context_sha256=row['context_sha256'],rgb_sha256=row['rgb_sha256'],artifact_sha256=digest(f))))
        return SimpleNamespace(returncode=0)
    r=run(a,execute=mock);assert r['status']=='complete';assert r['cases']['physical:v1']['status']=='evidence_ready'


def test_worker_failure_is_reported(tmp_path):
    p,_=prepared(tmp_path);r=run(args(tmp_path,p,run=True),execute=lambda *a,**k:SimpleNamespace(returncode=7));assert r['status']=='partial_or_blocked';assert r['cases']['physical:v1']['returncode']==7


def test_worker_success_missing_result_blocks(tmp_path):
    p,_=prepared(tmp_path);r=run(args(tmp_path,p,run=True),execute=lambda *a,**k:SimpleNamespace(returncode=0));assert r['status']=='partial_or_blocked'


def test_fov():
    K=np.array([[100.,0,49.5],[0,100,49.5],[0,0,1.]])
    assert fov_y(K,(100,100))==pytest.approx(math.degrees(2*math.atan(.5)))
    K[0,2]+=1
    with pytest.raises(ValueError,match='centred'):fov_y(K,(100,100))


def test_output_protection(tmp_path):
    p,row=prepared(tmp_path)
    with pytest.raises(ValueError,match='outside sources'):run(args(tmp_path,p,output=str(Path(row['context'])/'bad')))
    with pytest.raises(ValueError,match='outside sources'):run(args(tmp_path,p,output=str(Path(row['image']).parent/'bad')))


def test_rdf_requires_separate_worker(tmp_path):
    p,_=prepared(tmp_path);r=run(args(tmp_path,p,stage='rdf'));assert 'explicit separate' in r['cases']['physical:v1']['error']


def test_normal_precision_plan(tmp_path):
    p,_=prepared(tmp_path)
    a=args(tmp_path,p,stage='normals',normal_revision='a'*40,normal_axes=np.eye(3).tolist(),normal_precision='bf16',normal_model='facebook/sapiens2-normal-5b')
    r=run(a);assert r['status']=='complete'
    cmd=r['cases']['physical:v1']['command'];assert cmd[cmd.index('--precision')+1]=='bf16'
    a.output=str(tmp_path/'bad');a.normal_precision='unknown'
    r=run(a);assert r['status']=='partial_or_blocked' and 'invalid normal precision' in r['cases']['physical:v1']['error']

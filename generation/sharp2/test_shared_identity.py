import numpy as np
import pytest
from shared_identity import candidates, replay, run, read_view, REVISION
from metric_integrity import digest


def fake_forward(s,p,e):
    # Native centimeters, known pose, skeletal scale, expression; no real MHR.
    v=np.array([[0.,0.,0.],[10.,0.,0.],[0.,10.,0.]])
    v[:,0]+=s[0]*2+p[-68]
    v[:,1]+=p[0]+e[0]
    return v


def view(id,x,pose=0):
    s=np.full(45,x,dtype=float); c=np.full(28,x,dtype=float); p=np.zeros(204);p[0]=pose;p[-68]=x
    e=np.zeros(72);t=np.array([0.,0.,2.]);v=fake_forward(s,p,e)*[.01,-.01,-.01]+t
    return dict(id=id,hashes={'image':id},meta={'same':True},vertices=v,faces=np.array([[0,1,2]]),shape=s,scale=c,params=p,expression=e,camera_translation=t)


def test_robust_candidate():
    vs=[view('front',0),view('side',.1,10),view('back',.2,20),view('bad',15,30),view('hold',-50,40)]
    r=candidates(vs,'front',['hold']);assert r['medoid']=='side';assert r['candidate']['shape']==[.1]*45
    assert 'hold' not in r['medoid_cost'];assert r['candidate']['native_scale_tail'][0]==.1
    assert all(v['params'][0]==i*10 for i,v in enumerate(vs))


def test_two_view_tie():
    assert candidates([view('a',0),view('b',10)],'b')['medoid']=='b'


def test_replay_preserves_pose_and_expression():
    vs=[view('a',0,10),view('b',1,20),view('c',1.1,30)]
    vs[1]['expression'][0]=8;vs[1]['vertices']=fake_forward(vs[1]['shape'],vs[1]['params'],vs[1]['expression'])*[.01,-.01,-.01]+vs[1]['camera_translation']
    r=replay(vs,candidates(vs,'a'),fake_forward)
    assert all(e['max']==0 for e in r['own'].values())
    assert r['medoid']['b']['max']==0
    assert r['primary']['b']['rmse']==pytest.approx(.03)
    assert vs[1]['expression'][0]==8 and vs[1]['params'][0]==20


def test_replay_rejects_bad_convention():
    vs=[view('a',0),view('b',1)];vs[0]['vertices'][0,0]+=.01
    with pytest.raises(ValueError,match='replay mismatch'):replay(vs,candidates(vs,'a'),fake_forward)


@pytest.mark.parametrize('bad',['model','topology','duplicate','holdout','one'])
def test_reject(bad):
    vs=[view('a',0),view('b',1)];h=[]
    if bad=='model':vs[1]['meta']={'different':True}
    if bad=='topology':vs[1]['faces']=np.array([[2,1,0]])
    if bad=='duplicate':vs[1]['hashes']['image']='a'
    if bad=='holdout':h=['b']
    if bad=='one':vs.pop()
    with pytest.raises(ValueError):candidates(vs,'a',h)


def fixture(tmp,id,x):
    image=tmp/f'{id}.png'; mask=tmp/f'{id}_mask.png'; raw=tmp/f'{id}.npz'
    image.write_bytes(id.encode()); mask.write_bytes(b'mask')
    v=view(id,x)
    np.savez(raw,schema='sharp2.mhr_evidence/1',source_revision=REVISION,checkpoint_sha256='a'*64,mhr_sha256='b'*64,config_sha256='c'*64,inference_type='body',image_sha256=digest(image),mask_sha256=digest(mask),vertices=v['vertices'],faces=v['faces'],shape_params=v['shape'],scale_params=v['scale'],mhr_model_params=v['params'],expr_params=v['expression'],camera_translation=v['camera_translation'])
    return id,raw,image,mask


def test_run_is_read_only(tmp_path):
    entries=[fixture(tmp_path,'a',0),fixture(tmp_path,'b',.2)]; paths=[p for e in entries for p in e[1:]]; before=[digest(p) for p in paths]
    out=tmp_path/'report.json';r=run('subject','same morphology','a',entries,out)
    assert out.exists() and not r['geometry_published'] and not r['anatomical_binding_qualified'] and r['model_replay'] is None
    assert before==[digest(p) for p in paths]
    with pytest.raises(FileExistsError):run('subject','same morphology','a',entries,out)


def test_bad_image_digest(tmp_path):
    e=fixture(tmp_path,'a',0);e[2].write_bytes(b'changed')
    with pytest.raises(ValueError,match='digest mismatch'):read_view(*e)


def test_wrong_model(tmp_path):
    entries=[fixture(tmp_path,'a',0),fixture(tmp_path,'b',.2)];model=tmp_path/'model.pt';model.write_bytes(b'wrong')
    with pytest.raises(ValueError,match='wrong MHR'):run('subject','session','a',entries,tmp_path/'report.json',model=model)


def test_exact_torchscript_path(tmp_path):
    import torch
    class SyntheticMHR(torch.nn.Module):
        def forward(self,s,p,e):
            v=torch.tensor([[0.,0.,0.],[10.,0.,0.],[0.,10.,0.]],device=s.device)[None]
            off=torch.stack((s[:,0]*2+p[:,-68],p[:,0]+e[:,0],p[:,0]*0),dim=-1)
            return v+off[:,None],off
    m=tmp_path/'model.pt';torch.jit.trace(SyntheticMHR(),(torch.zeros(1,45),torch.zeros(1,204),torch.zeros(1,72))).save(str(m))
    entries=[fixture(tmp_path,'a',0),fixture(tmp_path,'b',.2)]
    for e in entries:
        with np.load(e[1],allow_pickle=False) as a: fields={k:a[k] for k in a.files}
        fields['mhr_sha256']=digest(m); np.savez(e[1],**fields)
    r=run('subject','session','a',entries,tmp_path/'report.json',model=m)
    assert r['model_replay']['own']['b']['max']<1e-7
    assert r['model_replay']['primary']['b']['rmse']==pytest.approx(.006,abs=1e-7)
    assert not r['metric_validated']

from dataclasses import replace
import json
import pytest
import torch
from geometry_evidence import DepthObservation,collect,propose
from robust_fusion import solve
from fusion_presets import resolve

SHA='a'*64

def scene():
    d=torch.full((64,64),2.,dtype=torch.float64)
    k=d.new_tensor([[80,0,31.5],[0,80,31.5],[0,0,1]])
    return d,k

def obs(d,k,name='moge',family=None,support=None):
    return DepthObservation(name,family or name,'test-revision',SHA,k,d,torch.ones_like(d) if support is None else support,True)

def test_relative_scale_and_no_vote_amplification():
    d,k=scene(); a=d.clone();a[20:40,20:40]*=1.04
    one=collect(d,k,SHA,[obs(a*3,k)])
    two=collect(d,k,SHA,[obs(a*3,k),obs(a*7,k,'sapiens')])
    torch.testing.assert_close(one['target'],two['target']);torch.testing.assert_close(one['weight'],two['weight'])
    assert two['source_count'][30,30]==2 and two['target'][30,30]>2
    json.dumps(two['report'],allow_nan=False)

def test_conflicting_local_depth_and_missing():
    d,k=scene();a=d.clone();b=d.clone();a[25:37,25:37]*=1.06;b[25:37,25:37]/=1.06
    b[5,5]=float('nan');e=collect(d,k,SHA,[obs(a,k),obs(b,k,'sapiens')])
    assert e['conflict'][30,30] and e['weight'][30,30]==0 and e['target'][30,30]==2
    assert e['source_count'][5,5]==1 and e['weight'][5,5]>0 and not e['edge_x'][5,4]
    assert not e['edge_x'][30,24]

def test_local_rejection_is_not_a_vote():
    d,k=scene();a=d.clone();b=d.clone();a[25:37,25:37]*=1.04;b[30,30]*=2
    e=collect(d,k,SHA,[obs(a,k),obs(b,k,'sapiens')])
    assert e['local_rejection'][30,30] and e['weight'][30,30]==0
    assert e['weight'][29,29]>0

def test_source_order_and_input_immutable():
    d,k=scene();a=d.clone();a[20:40,20:40]*=1.04;b=d.clone()
    o=[obs(a,k),obs(b,k,'sapiens')];before=a.clone();x=collect(d,k,SHA,o);y=collect(d,k,SHA,o[::-1])
    for name in ('target','weight','source_bits','edge_x','edge_y'):torch.testing.assert_close(x[name],y[name])
    assert torch.equal(a,before) and torch.equal(d,b)

@pytest.mark.parametrize('bad',[{'image_sha256':'b'*64},{'projection_validated':False},{'revision':''}])
def test_provenance_rejected(bad):
    d,k=scene()
    with pytest.raises(ValueError):collect(d,k,SHA,[replace(obs(d,k),**bad)])

def test_camera_and_family_rejected():
    d,k=scene();k2=k.clone();k2[0,0]+=1
    with pytest.raises(ValueError):collect(d,k,SHA,[obs(d,k2)])
    with pytest.raises(ValueError):collect(d,k,SHA,[obs(d,k),obs(d,k,'moge-other','moge')])

def test_invalid_reference_and_global_rejection():
    d,k=scene();d[2,2]=float('nan');a=d.clone();a[:,:32]*=2
    out,e,r=propose(d,k,SHA,[obs(a,k)])
    assert not r['guidance_applied'] and e['report']['admitted']==0
    torch.testing.assert_close(out,d,equal_nan=True)

def test_proposal_and_graph_cuts():
    d,k=scene();a=d.clone();a[20:40,20:40]*=1.04;b=d.clone();b[30,30]*=2
    out,e,r=propose(d,k,SHA,[obs(a,k),obs(b,k,'sapiens')])
    assert r['guidance_applied'],r
    assert out[30,30]==2 and out[25,25]>2
    assert out.shape==d.shape and e['report']['metric_validated'] is False
    p=resolve()['settings'];mask=torch.zeros_like(d[:,:-1],dtype=torch.bool)
    with pytest.raises(ValueError):solve(d,a,torch.ones_like(d),k,torch.ones_like(d),0,p,edge_mask=(mask,mask))

def test_no_cross_cut_smoothing():
    d,k=scene();h=d.clone();h[:,:32]*=1.05;w=torch.ones_like(d);x=torch.ones_like(d[:,:-1],dtype=torch.bool);x[:,31]=False;y=torch.ones_like(d[:-1],dtype=torch.bool)
    out,r=solve(d,h,w,k,w,0,resolve()['settings'],edge_mask=(x,y))
    assert r['guidance_applied']
    torch.testing.assert_close(out[:,32:],d[:,32:],rtol=0,atol=1e-10)

def test_source_jump_hidden_by_average():
    d,k=scene();a=d.clone();a[:,:32]*=torch.exp(d.new_tensor(.05));a[:,32:]*=torch.exp(d.new_tensor(-.05))
    e=collect(d,k,SHA,[obs(a,k),obs(d,k,'sapiens')])
    assert (e['weight']>0).all() and not e['edge_x'][:,31].any()
    assert ((e['target'][:,31]/e['target'][:,32]).log().abs()<.08).all()

def test_normals_are_distinct_constraints():
    from geometry_evidence import NormalObservation
    d,k=scene();a=torch.ones_like(d);n=d.new_zeros((*d.shape,3));n[...,2]=-1
    n[:,32:]*=-1;n[20:24,20:24]=d.new_tensor([1,0,0]);a[10,10]=0
    o=NormalObservation('sapiens-normal','sapiens','test',SHA,k,n,a,True)
    out,e,r=propose(d,k,SHA,[obs(d,k,'sapiens')],normal=o)
    assert r['guidance_applied'] and r['normal_edges']>0
    assert not e['normal_admitted'][20:24,20:24].any() and not e['normal_admitted'][10,10]
    assert e['normal_admitted'][30,31] and e['normal_admitted'][30,32]
    assert (e['source_count']==1).all() and not e['report']['normal']['independence_claim']
    torch.testing.assert_close(out,d)
    with pytest.raises(ValueError):propose(d,k,SHA,[obs(d,k)],normal=replace(o,image_sha256='b'*64))

@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_multisource_cuda_parity():
    d,k=scene();a=d.clone();a[20:40,20:40]*=1.04
    def run(d,k,a):return propose(d,k,SHA,[obs(a,k),obs(d,k,'sapiens')])
    x,e,_=run(d,k,a);y,f,_=run(d.cuda(),k.cuda(),a.cuda())
    torch.testing.assert_close(x,y.cpu(),atol=1e-5,rtol=1e-5)
    assert torch.equal(e['source_bits'],f['source_bits'].cpu())

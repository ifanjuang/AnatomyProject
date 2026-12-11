import json
import numpy as np
import pytest
import torch
from camera_contract import intrinsics
from cross_source import depth_agreement
from regional_proposal import propose
from relief_field import weights,graph_falloff
from robust_fusion import solve
from fusion_presets import resolve
from relief_guard import evaluate,retry_target
from multisource_job import G
from metric_integrity import digest


def grid(h=64,w=64,f=100.):
    z=torch.full((h,w),2.);K=torch.tensor(intrinsics(f,z.shape),dtype=z.dtype)
    return z,K


def test_regional_scope_frozen_single_scale_and_no_promotion():
    z,K=grid();prior=z*1.2;prior[:32]*=1.02;prior[48:]*=.7
    global_report=depth_agreement(prior,z,z.bool().to(z.dtype));assert not global_report['accepted']
    r,m=propose(z,prior,z.bool(),K)
    assert r['status']=='numerical_proposal' and not r['metric_validated'] and not r['geometry_publication_allowed']
    assert r['scale']==global_report['relative_scale'] and r['compatible_regions']==48
    assert torch.equal(m['solver_target'][48:],m['solver_reference'][48:])
    assert not m['transport_admission'][48:].any()
    assert torch.equal(m['solver_reference'],z*r['scale'])
    subject=z.bool();subject[48:]=False
    a,n=propose(z,prior,z.bool(),K,subject=subject)
    assert a['subject_conditioned'] and a['agreement']['accepted'] and a['scale']!=r['scale']
    assert not n['transport_admission'][48:].any()
    assert a['scope_coverage']==1
    support=torch.zeros_like(subject);support[:4,:32]=True
    b,_=propose(z,prior,support,K,subject=subject);assert b['status']=='rollback'


def test_directional_turn_weights_and_falloff_cuts():
    z,K=grid();x=torch.arange(z.shape[1],dtype=z.dtype);z+=.008*(x-32).abs()[None,:]
    e=weights(z,z,K,z.bool());assert e['feature'][32,32]>.5
    assert e['weight_x'][32,31]<e['weight_y'][31,32]
    # A finite-depth discontinuity is not connected by graph attenuation.
    z[:,32:]*=1.5;e=weights(z,z,K,z.bool());assert not e['edge_x'][:,31].any()
    seed=torch.zeros_like(z,dtype=torch.bool);seed[32,30]=True
    t=graph_falloff(z.bool(),e['edge_x'],e['edge_y'],e['cost_x'],e['cost_y'],seeds=seed,boundaries=False)
    assert t[32,30]==0 and t[32,31]<1 and (t[:,32:]==1).all()
    assert t[0,0]==1
    with pytest.raises(ValueError,match='cost'):graph_falloff(z.bool(),e['edge_x'],e['edge_y'],e['cost_x']*0,e['cost_y'])


def test_solver_anchor_and_edge_weights_are_optional_and_bounded():
    z,K=grid();prior=z*1.05;w=torch.ones_like(z);p=resolve('preserve-detail')['settings']
    x,r=solve(z,prior,w,K,w,0,p,anchor_weight=torch.zeros_like(z))
    assert r['guidance_applied'];torch.testing.assert_close(x,z)
    wx=torch.ones_like(z[:,:-1]);wy=torch.ones_like(z[:-1]);wx[:,31]=0
    prior[:,32:]=z[:,32:]
    x,r=solve(z,prior,w,K,w,0,p,edge_weight=(wx,wy));assert r['guidance_applied']
    torch.testing.assert_close(x[:,32:],z[:,32:],rtol=0,atol=1e-6)
    with pytest.raises(ValueError,match='anchor'):solve(z,prior,w,K,w,0,p,anchor_weight=w*2)
    with pytest.raises(ValueError,match='weights'):solve(z,prior,w,K,w,0,p,edge_weight=(wx*-1,wy))


def plane(h=24,w=24,f=48.):
    z,K=grid(h,w,f);y,x=torch.meshgrid(torch.arange(h),torch.arange(w),indexing='ij')
    p=torch.stack(((x-(w-1)/2)*z/f,(y-(h-1)/2)*z/f,z),-1).reshape(1,-1,3)
    q=torch.zeros((1,h*w,4));q[...,0]=1;s=torch.full_like(p,.035);o=torch.full((1,h*w),.99)
    return G(p,s,q,torch.full_like(p,.25),o),z,K,x


def test_relief_gate_ignores_native_occlusion_and_rejects_artificial_gap():
    g,z,K,_=plane();g2=g._replace(mean_vectors=g.mean_vectors.clone());g2.mean_vectors[0,12::24,2]+=.3
    visible=torch.ones(g.mean_vectors.shape[1],dtype=torch.bool)
    r,bad=evaluate(g,g2,[1,24,24],48.,(24,24),visible)
    assert not r['accepted'] and bad.any()
    r,bad=evaluate(g2,g2,[1,24,24],48.,(24,24),visible)
    assert r['accepted'] and not bad.any()


@pytest.mark.parametrize("coherent",[False,True])
def test_complete_rejected_global_regional_local_retry_and_orbit(tmp_path,coherent):
    from native_spatial import moments,compare
    from native_visibility import thickness
    from native_transport import execute
    from test_perspective_audit import OrbitReference
    from PIL import Image
    g,z,K,x=plane();grid=[1,24,24];f=48.;r=OrbitReference();hw=tuple(z.shape)
    m=thickness(g,moments(g.mean_vectors[0],g.quaternions[0],g.singular_values[0],g.opacities[0],grid,f,hw,r),f,hw,r)
    prior=z*1.1*(1+.035*torch.sin(x/5.));prior[16:]*=.72
    report,maps=compare(m,m,prior,K,'a'*64,solve=True);assert not report['scale_candidate_admitted'] and not report['solver']['guidance_applied']
    rr,rm=propose(m['depth'],prior,maps['fixed_support'],K);report['regional_proposal']=rr;maps.update(rm)
    image=tmp_path/'image.png';Image.new('RGB',(24,24),(137,137,137)).save(image)
    p=g.mean_vectors.clone()
    execute(g,None,grid,f,hw,r,maps,report,{'image':image},{'image':digest(image)},tmp_path,'000000',publish=True,regional=True,coherent=coherent,perspective_options={'preset':'vr','max_pixels':576})
    result=report['native_transport'];assert result['status']=='regional_diagnostic_candidate'
    attempts=result['transaction']['attempts'];assert attempts[0]['variant']=='original' and 'candidate:native_turn_changed' in attempts[0]['reasons']
    if coherent:assert any(a['variant']=='coherent_graph' and 'candidate:no_log_target_gain' in a['reasons'] for a in attempts)
    assert attempts[-1]['variant']=='local_attenuation' and attempts[-1]['strength']==.5 and not attempts[-1]['reasons']
    assert result['log_moment_gate']['relief_guard']['accepted'] and result['transaction']['changed']>0
    assert (maps['local_retry_attenuation']<1).any() and not torch.equal(maps['transport_target_used'],maps['solver_target'])
    assert result['perspective_audit']['executed_views']>=17
    detail=json.loads((tmp_path/'regional_perspective/report.json').read_text());assert detail['maximum_executed_orbit_degrees']==pytest.approx(45.)
    assert not report['scale_candidate_admitted'] and not report.get('geometry_published',False)
    assert not list(tmp_path.rglob('*.ply')) and torch.equal(p,g.mean_vectors)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='requires CUDA tensors')
def test_regional_cuda_solver_parity():
    z,K=grid();prior=z*1.2;prior[:32]*=1.02;prior[48:]*=.7
    a,m=propose(z,prior,z.bool(),K);b,n=propose(z.cuda(),prior.cuda(),z.bool().cuda(),K.cuda())
    assert a['status']==b['status']=='numerical_proposal'
    torch.testing.assert_close(m['solver_target'],n['solver_target'].cpu(),atol=1e-5,rtol=1e-5)
    assert torch.equal(m['transport_admission'],n['transport_admission'].cpu())

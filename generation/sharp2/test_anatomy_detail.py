import json
import numpy as np
import pytest
import torch
from anatomy_detail import propose
from camera_contract import intrinsics


def fixture(h=48,w=64):
    y,x=torch.meshgrid(torch.arange(h,dtype=torch.float32),torch.arange(w,dtype=torch.float32),indexing='ij')
    base=2*torch.exp(.0005*x+.0003*y)
    a=torch.ones_like(base);K=base.new_tensor(intrinsics(100.,base.shape))
    return base,a,K,x,y


def test_scale_only_no_shape_change():
    h,a,k,_,_=fixture();m,r=propose(h*1.25,h,a,k)
    torch.testing.assert_close(m['hybrid'],h*1.25);assert r['relative_scale_applied'];assert r['detail_pixels']==0


def test_fine_relief_and_bound():
    h,a,k,x,y=fixture();dp=h*torch.exp(.012*torch.sin(x*1.4)+.003*torch.sin(y*.08))
    m,r=propose(dp,h,a,k);assert r['status']=='diagnostic_candidate';assert r['normal_gate']=='not_supplied_diagnostic_only'
    assert r['max_abs_log_detail']<=.015+1e-7
    assert float((m['log_detail']*torch.sin(x*1.4)).mean())>.001
    assert float((m['log_detail']*torch.sin(y*.08)).mean().abs())<.0005
    assert not r['geometry_published']


def test_discontinuity_and_mask():
    h,a,k,x,y=fixture();h[:,32:]*=2.;dp=h.clone();dp[:,32:]*=torch.exp(.015*torch.sin(x[:,32:]*1.3));a[:5]=0
    m,r=propose(dp,h,a,k)
    assert r['relative_scale_applied'];assert torch.isnan(m['hybrid'][:5]).all()
    assert not m['admitted'][:6].any() and not m['admitted'][:,31:33].any()
    torch.testing.assert_close(m['log_detail'][:,:31],torch.zeros_like(h[:,:31]),atol=1e-6,rtol=0)


def test_large_morphology_disagreement_stops():
    h,a,k,x,y=fixture();dp=h.clone();dp[:,:32]*=1.6
    m,r=propose(dp,h,a,k);assert not r['relative_scale_applied'];assert r['status']=='sapiens_only_unaligned_scale'
    torch.testing.assert_close(m['hybrid'],h)


def test_normals_reject_unsupported_ripple():
    h,a,k,x,y=fixture();h.fill_(2);dp=h*torch.exp(.025*torch.sin(x*1.4));n=torch.zeros((*h.shape,3));n[...,2]=-1
    m,r=propose(dp,h,a,k,normals=n);assert r['detail_pixels']==0;torch.testing.assert_close(m['hybrid'],m['sapiens'],atol=1e-5,rtol=1e-5)


def test_missing_normals_cannot_be_corroboration():
    h,a,k,x,y=fixture();dp=h*torch.exp(.012*torch.sin(x));n=torch.full((*h.shape,3),float('nan'))
    m,r=propose(dp,h,a,k,normals=n);assert r['detail_pixels']==0;assert r['normal_comparable_pixels']==0


def test_sealed_audit_and_camera_rejection(tmp_path):
    from test_spatial_grade_audit import sealed_job
    from audit_anatomy_detail import run
    from metric_integrity import digest
    job,_,f,w,h=sealed_job(tmp_path);image=job/'cache/000000.png';native=job/'native_reference/000000.ply';sha=digest(native)
    with np.load(job/'cache/000000.npz') as data:z=data['depth']
    pointmap=tmp_path/'sapiens.npz';K=intrinsics(f,(h,w))
    fields=dict(depth=z*.8,alpha=np.ones_like(z),image_sha256=digest(image),convention='camera_z_m_aligned',reference_intrinsics=K,reprojection_report=json.dumps({'accepted':True}),source_contract=json.dumps({'adapter':'sapiens2_transformers_v5.25_contract','model_id':'synthetic_test'}))
    np.savez(pointmap,**fields);r=run(job,pointmap,tmp_path/'audit');assert r['relative_scale_applied'];assert digest(native)==sha
    assert (tmp_path/'audit/maps.npz').exists();assert not r['geometry_published']
    fields['reference_intrinsics']=K*2;np.savez(pointmap,**fields)
    with pytest.raises(ValueError,match='camera contract'):run(job,pointmap,tmp_path/'bad')


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    h,a,k,x,y=fixture();dp=h*torch.exp(.012*torch.sin(x))
    c,_=propose(dp,h,a,k);g,_=propose(dp.cuda(),h.cuda(),a.cuda(),k.cuda());torch.testing.assert_close(c['hybrid'],g['hybrid'].cpu(),atol=1e-5,rtol=1e-5)


def test_normal_corroboration_positive():
    from surface_evidence import _depth_fields
    h,a,k,x,y=fixture(96,96);h.fill_(2.)
    # Compact supported relief; synthetic normals of the expected detail,
    # solely a test of the admission machinery, not independent evidence.
    patch=(x>=36)&(x<60)&(y>=36)&(y<60)
    dp=h*torch.exp(torch.where(patch,.006*torch.sin(x*1.4),0.))
    trial,_=propose(dp,h,a,k,steps=4)
    _,_,n=_depth_fields(trial['hybrid'],k,.08)
    m,r=propose(dp,h,a,k,normals=n,steps=4)
    assert r['normal_gate']=='candidate_corroborated'
    assert r['detail_pixels']>0
    torch.testing.assert_close(m['hybrid'],trial['hybrid'],atol=1e-6,rtol=1e-6)


def test_local_normal_pruning_preserves_unrelated_relief():
    from surface_evidence import _depth_fields
    h,a,k,x,y=fixture(96,128);h.fill_(2.)
    patch1=(x>=16)&(x<40)&(y>=35)&(y<60)
    patch2=(x>=85)&(x<109)&(y>=35)&(y<60)
    dp=h*torch.exp(torch.where(patch1|patch2,.006*torch.sin(x*1.4),0.))
    trial,_=propose(dp,h,a,k,steps=4)
    _,_,n=_depth_fields(trial['hybrid'],k,.08)
    # Flat normals conflict with the second patch only; distant valid patch survives.
    n[30:65,80:115]=n.new_tensor([0,0,-1])
    m,r=propose(dp,h,a,k,normals=n,steps=4)
    assert (m['admitted']&patch1).any()
    assert not (m['admitted']&patch2).any()
    assert r['normal_final_conflicts']==0

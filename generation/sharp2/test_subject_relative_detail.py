import math
import pytest
import torch
from anatomy_detail import propose
from multiband_fusion import screened_lowpass


def scene(n=128, *, focal_factor=3., z=3.6, cycles=5, amp=.006):
    uv=(torch.arange(n,dtype=torch.float64)+.5)/n
    y,x=torch.meshgrid(uv,uv,indexing='ij')
    base=torch.full_like(x,z); a=torch.ones_like(x)
    K=base.new_tensor([[n*focal_factor,0,(n-1)/2],[0,n*focal_factor,(n-1)/2],[0,0,1]])
    signal=torch.sin(x*2*math.pi*cycles)
    dp=base*(amp*signal).exp()
    interior=(x>.15)&(x<.85)&(y>.15)&(y<.85)
    return dp,base,a,K,signal,interior


def transfer(n,mode,**kw):
    dp,h,a,K,s,use=scene(n,**kw);m,r=propose(dp,h,a,K,mode=mode)
    assert r['status']=='diagnostic_candidate',r
    return float((m['log_detail'][use]*s[use]).sum()/(kw.get('amp',.006)*s[use].square().sum()))


def test_same_fov_same_relief_multiresolution():
    old=[transfer(n,'legacy') for n in (64,128,256)]
    new=[transfer(n,'subject_relative') for n in (64,128,256)]
    assert max(old)/min(old)>5
    assert max(new)/min(new)<1.05
    assert min(new)>.1


def test_band_attenuates_global_shape_and_finest_noise():
    low=transfer(256,'subject_relative',cycles=1)
    mid=transfer(256,'subject_relative',cycles=12)
    high=transfer(256,'subject_relative',cycles=100)
    assert mid>low*4 and mid>high*2


def test_subject_relative_cap_and_uniform_scale():
    dp,h,a,K,_,_=scene(128,focal_factor=30.,amp=.02)
    m,r=propose(dp,h,a,K,mode='subject_relative')
    cap=r['max_axial_displacement_relative_units']
    displacement=(m['hybrid']-m['sapiens']).abs().max()
    assert displacement<=cap+1e-10
    assert displacement>=cap*.95
    assert cap < 3.6*math.expm1(.015)/10
    scaled,r2=propose(dp*2,h*2,a,K,mode='subject_relative')
    torch.testing.assert_close(scaled['hybrid'],2*m['hybrid'],atol=1e-8,rtol=1e-8)
    assert r2['max_axial_displacement_relative_units']==pytest.approx(2*cap)
    assert r2['scale_is_metric'] is False


def test_cut_graph_and_missing_support():
    dp,h,a,K,_,_=scene(); dp[:,:64]=h[:,:64]; h[:,64:]*=2; dp[:,64:]*=2; a[:8]=0
    m,r=propose(dp,h,a,K,mode='subject_relative')
    assert r['relative_scale_applied']
    assert not m['admitted'][:9].any() and not m['admitted'][:,63:65].any()
    assert m['admitted'][:,65:].any()
    torch.testing.assert_close(m['log_detail'][:,:63],torch.zeros_like(h[:,:63]),atol=1e-8,rtol=0)


def test_screened_solver_cut_and_constant_preservation():
    field=torch.ones((29,35),dtype=torch.float64);field[:,18:]=0
    wx=torch.ones_like(field[:,:-1]);wx[:,17]=0;wy=torch.ones_like(field[:-1])
    out,info=screened_lowpass(field,wx,wy,5,7)
    assert info['converged'];torch.testing.assert_close(out,field)


def test_failed_filter_rolls_back(monkeypatch):
    import anatomy_detail
    dp,h,a,K,_,_=scene()
    monkeypatch.setattr(anatomy_detail,'screened_lowpass',lambda field,*args: (field,{'converged':False}))
    m,r=propose(dp,h,a,K,mode='subject_relative')
    assert r['status']=='sapiens_only_filter_rejected' and not r['geometry_published']
    torch.testing.assert_close(m['hybrid'],m['sapiens'])


def test_rejected_normals_cannot_create_relief():
    dp,h,a,K,_,_=scene();normals=torch.zeros((*h.shape,3),dtype=h.dtype);normals[...,2]=-1
    m,r=propose(dp,h,a,K,normals=normals,mode='subject_relative')
    assert r['normal_final_conflicts']==0
    assert r['detail_pixels']==0
    torch.testing.assert_close(m['hybrid'],m['sapiens'])


def test_fp32_512_solver_and_cap():
    dp,h,a,K,_,_=scene(512,focal_factor=30.,amp=.02)
    m,r=propose(dp.float(),h.float(),a.float(),K.float(),mode='subject_relative')
    assert r['status']=='diagnostic_candidate'
    assert all(v['converged'] for v in r['band_solves'])
    assert r['max_abs_axial_displacement_relative_units']<=r['max_axial_displacement_relative_units']+1e-6


def test_context_solver_failure_rolls_back(monkeypatch):
    import multiband_fusion
    dp,h,a,K,_,_=scene()
    monkeypatch.setattr(multiband_fusion,'screened_lowpass',lambda field,*args: (field,{'converged':False}))
    m,r=propose(dp,h,a,K,mode='subject_relative')
    assert r['status']=='sapiens_only_filter_rejected' and r['reason']=='context_solver_rejected'
    torch.testing.assert_close(m['hybrid'],m['sapiens'])

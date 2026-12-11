import json
import numpy as np
import pytest
import torch
from cross_source import depth_agreement
from camera_contract import intrinsics
from pointmap_validation import reprojection_report
from human_depth import load_guidance
from metric_integrity import digest


def data(device='cpu'):
    d=torch.full((64,80),2.,device=device);a=torch.ones_like(d)
    return d,a


def test_uniform_scale_and_isolated_outlier():
    d,a=data();h=d*3;h[3,4]=100
    r=depth_agreement(d,h,a)
    assert r['accepted'] and not r['metric_validated']
    assert r['relative_scale']==pytest.approx(1/3)
    assert r['p90_pixel_log_error']<1e-6


def test_spatial_disagreement_rejects_even_when_global_median_small():
    d,a=data();h=d*2;h[:,40:]=d[:,40:]*3
    r=depth_agreement(d,h,a)
    assert not r['accepted'] and r['reason']=='spatial_depth_disagreement'
    assert r['max_region_log_error']==pytest.approx(np.log(1.5)/2,rel=1e-5)
    # No per-region recalibration is applied.
    assert r['relative_scale']==pytest.approx(1/np.sqrt(6),rel=1e-5)


def test_invalid_support_and_bad_alpha():
    d,a=data();h=d.clone();h[:,:10]=float('nan')
    r=depth_agreement(d,h,a);assert not r['accepted'] and r['unknown_regions']>0
    a.fill_(0);assert not depth_agreement(d,d,a)['accepted']
    a[0,0]=float('nan')
    with pytest.raises(ValueError,match='alpha'):depth_agreement(d,d,a)


def test_camera_hypothesis_preserves_reference():
    h,w=64,80; actual=intrinsics(100,(h,w));actual[0,2]+=3;actual[1,2]-=2;actual[1,1]=110
    ref=intrinsics(70,(h,w)); y,x=np.indices((h,w));z=2+x*.01
    p=np.stack([(x-actual[0,2])*z/100,(y-actual[1,2])*z/110,z],-1)
    r=reprojection_report(p,np.ones((h,w)),(h,w),[[1,0,0],[0,1,0]],np.eye(3),ref)
    assert not r['accepted'];fit=r['implicit_camera'];assert not fit['auto_applied']
    np.testing.assert_allclose(fit['intrinsics'],actual,atol=1e-4)
    assert fit['candidate_holdout']['p95_px']<1e-4
    assert fit['reference_holdout']['p95_px']>5
    r2=reprojection_report(p*7,np.ones((h,w)),(h,w),[[1,0,0],[0,1,0]],np.eye(3),ref)
    np.testing.assert_allclose(r2['implicit_camera']['intrinsics'],fit['intrinsics'],atol=1e-4)


@pytest.mark.parametrize('verified,disagree,applied',[(False,False,False),(True,True,False),(True,False,True)])
def test_guarded_loader(tmp_path,verified,disagree,applied):
    d,a=data();h=d*2
    if disagree:h[:,40:]=d[:,40:]*3
    im=tmp_path/'rgb';im.write_bytes(b'RGB');p=tmp_path/'human.npz';extra={}
    if verified:extra=dict(reference_intrinsics=intrinsics(100,d.shape),reprojection_report=json.dumps({'accepted':True}))
    np.savez(p,depth=h.numpy(),alpha=a.numpy(),image_sha256=digest(im),convention='camera_z_m_aligned',**extra)
    out,r=load_guidance(p,im,d.numpy(),100,fusion='multiband-guarded');assert r['guidance_applied']==applied
    np.testing.assert_allclose(out,d.numpy());json.dumps(r,allow_nan=False)
    # Old multiband is still explicitly selectable, even if agreement fails.
    _,old=load_guidance(p,im,d.numpy(),100,fusion='multiband');assert old['guidance_applied']


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    d,a=data();h=d*2;h[:,40:]=d[:,40:]*3
    x=depth_agreement(d,h,a);y=depth_agreement(d.cuda(),h.cuda(),a.cuda())
    assert x['accepted']==y['accepted'];assert x['relative_scale']==pytest.approx(y['relative_scale'],rel=1e-6)


def test_exact_pixel_tail_and_scale_limit():
    d,a=data();h=d*2;h[::5]=d[::5]*4
    r=depth_agreement(d,h,a);assert not r['accepted'] and r['exact_tail_fraction']>.1
    r=depth_agreement(d,d*20,a);assert not r['accepted'] and r['reason']=='scale_outside_guard_bound'


def test_sparse_normals_orientation_and_independent_scale():
    from cross_source import normal_agreement
    d,a=data();K=d.new_tensor(intrinsics(100,d.shape));n=torch.zeros((*d.shape,3));n[...,2]=-1
    r=normal_agreement(d,d*7,a,n,K)
    assert r['reference']['p90_axis_deg']==pytest.approx(0,abs=.03)
    assert r['candidate']['p90_axis_deg']==pytest.approx(0,abs=.03)
    n[...,2]=1;r=normal_agreement(d,d,a,n,K)
    assert r['reference']['opposed_fraction']==1 and r['reference']['p90_axis_deg']==0
    n[...,2]=0;n[...,0]=1;r=normal_agreement(d,d,a,n,K)
    assert r['reference']['p90_axis_deg']==pytest.approx(90)


def test_guarded_normal_gate(tmp_path):
    d,a=data();im=tmp_path/'rgb';im.write_bytes(b'RGB');p=tmp_path/'human.npz';n=np.zeros((*d.shape,3),np.float32);n[...,0]=1
    np.savez(p,depth=d.numpy(),alpha=a.numpy(),normals=n,uncertainty=np.ones(d.shape,np.float32),normal_convention='camera_xyz_aligned',image_sha256=digest(im),convention='camera_z_m_aligned',reference_intrinsics=intrinsics(100,d.shape),reprojection_report=json.dumps({'accepted':True}))
    out,r=load_guidance(p,im,d.numpy(),100,fusion='multiband-guarded');assert r['guidance_applied'] and not r['normal_map']['applied_as_constraint'];assert r['normal_agreement']['uncertainty_semantics']=='raw_unweighted';np.testing.assert_allclose(out,d.numpy())


def test_benchmark_passes_cli_modes_not_schema(tmp_path,monkeypatch):
    import benchmark_human as b
    import sys
    cache=tmp_path/'job';(cache/'cache').mkdir(parents=True); guidance=tmp_path/'g.npz';guidance.touch();out=tmp_path/'bench'
    manifest=dict(signature=dict(source=[['a.jpg',1,1]],camera_contract_version=1,focal=100,focal_unit='px'),frames=[dict(name='000000',focal_px=100)])
    (cache/'cache/depth_manifest.json').write_text(json.dumps(manifest))
    calls=[]
    def run(cmd,log):
        calls.append(cmd);return {'exit_code':0,'job':str(cache)}
    monkeypatch.setattr(b,'execute',run);monkeypatch.setattr(b,'audit',lambda p:{'status':'passed'})
    monkeypatch.setattr(sys,'argv',['benchmark_human',str(cache),str(guidance),str(out)])
    assert b.main()==0 and len(calls)==6
    assert not any('--camera-contract-version' in arg for cmd in calls for arg in cmd)
    assert calls[-1][-2:]==['--human-fusion','multiband-guarded']
    assert calls[-2][-2:]==['--human-fusion','multiband']

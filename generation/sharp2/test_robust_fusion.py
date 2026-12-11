import json
import pytest
import torch
from robust_fusion import solve
from fusion_presets import resolve


def scene(n=32,dtype=torch.float64):
    d=torch.full((n,n),2.,dtype=dtype); K=d.new_tensor([[n,0,(n-1)/2],[0,n,(n-1)/2],[0,0,1]])
    return d,K


def test_normal_slope_and_resolution():
    slopes=[]
    for n in (32,64,128):
        d,K=scene(n);a=torch.ones_like(d);normal=d.new_zeros((n,n,3));normal[...,0]=.2;normal[...,2]=-1
        p=resolve()['settings'];out,r=solve(d,d,a,K,a,0,p,normals=normal)
        assert r['guidance_applied'],r
        delta=(out/d).log();slope=float(delta[n//2,3*n//4]-delta[n//2,n//4]);slopes.append(slope)
        assert slope>0.005
    assert max(slopes)/min(slopes)<1.25


def test_isolation_identity_and_fallback():
    d,K=scene();d[:,16:]=4;a=torch.ones_like(d);h=d.clone();h[:,:16]*=1.05
    p=resolve()['settings'];a[4:8,4:8]=0
    out,r=solve(d,h,torch.ones_like(d),K,a,0,p)
    assert r['guidance_applied'];torch.testing.assert_close(out[:,16:],d[:,16:]);torch.testing.assert_close(out[4:8,4:8],d[4:8,4:8]);assert out[16,8]>2
    p={**p,'iterations':1,'tolerance':1e-12};out,r=solve(d,h,torch.ones_like(d),K,a,0,p);assert not r['guidance_applied'];torch.testing.assert_close(out,d)


def test_preset(tmp_path):
    p=tmp_path/'p.json';p.write_text(json.dumps({'schema_version':1,'base':'preserve-detail','overrides':{'iterations':512}}));assert resolve(str(p))['settings']['iterations']==512
    p.write_text(json.dumps({'schema_version':1,'base':'balanced','overrides':{'max_log_correction':2}}));
    with pytest.raises(ValueError):resolve(str(p))


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    d,K=scene(dtype=torch.float32);a=torch.ones_like(d);h=d.clone();h[:16]*=1.05
    p=resolve()['settings'];x,r=solve(d,h,a,K,a,0,p);y,s=solve(d.cuda(),h.cuda(),a.cuda(),K.cuda(),a.cuda(),0,p)
    assert r['guidance_applied'] and s['guidance_applied'];torch.testing.assert_close(x,y.cpu(),atol=1e-5,rtol=1e-5)


def test_guarded_integration_field_and_preset(tmp_path):
    import numpy as np
    from metric_integrity import digest
    from human_depth import load_guidance
    d,K=scene(dtype=torch.float32);h=d.clone();h[8:24,8:24]*=1.05;h[2:4,2:4]*=2
    img=tmp_path/'rgb';img.write_bytes(b'img');p=tmp_path/'g.npz';diag=tmp_path/'diag.npz'
    np.savez(p,depth=h.numpy(),alpha=np.ones(d.shape,np.float32),image_sha256=digest(img),convention='camera_z_m_aligned',reference_intrinsics=K.numpy(),reprojection_report=json.dumps({'accepted':True}))
    out,r=load_guidance(p,img,d.numpy(),32,fusion='screened-guarded',fusion_preset='preserve-detail',local_diagnostics_path=diag)
    assert r['guidance_applied'],r
    assert r['preset']['base']=='preserve-detail' and r['deformation_field']['diagnostic_only']
    assert out[2,2]==2 and out[16,16]>2
    with np.load(diag) as x:
        assert np.isnan(x['delta_log_z'][2,2]) and np.isnan(x['delta_du'][2,4]) and np.isfinite(x['delta_log_z'][16,16])
    json.dumps(r,allow_nan=False)


def test_deformation_field_derivatives():
    from deformation_field import build
    d,K=scene();x=torch.arange(32,dtype=d.dtype)[None,:];out=d*(.002*x).exp();w=torch.ones_like(d);w[:,15]=0
    q=build(d,out,w);torch.testing.assert_close(q['delta_du'][:,2:14],torch.full((32,12),.002,dtype=d.dtype))
    assert torch.isnan(q['delta_du'][:,14:17]).all()


def test_fp32_screened_budget_and_fallback():
    d,K=scene(512,dtype=torch.float32);a=torch.ones_like(d);n=d.new_zeros((*d.shape,3));n[...,0]=.2;n[...,2]=-1
    p={**resolve()['settings'],'preconditioner':'jacobi'};out,r=solve(d,d,a,K,a,0,p,normals=n)
    assert not r['guidance_applied'];torch.testing.assert_close(out,d)
    out,r=solve(d,d,a,K,a,0,{**p,'iterations':1024},normals=n)
    assert r['guidance_applied'] and r['pcg'][0]['residual']<=r['pcg'][0]['rhs_norm']*p['tolerance']

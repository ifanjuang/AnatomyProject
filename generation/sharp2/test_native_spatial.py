import numpy as np
import pytest
import torch
from native_spatial import moments,compare,run
from reference_raster import ReferenceRaster
from camera_contract import intrinsics


def test_rendered_log_moments_and_layer_share():
    p=torch.tensor([[0.,0.,2.],[0.,0.,4.]])
    q=torch.tensor([[1.,0.,0.,0.]]*2);s=torch.tensor([[.2]*3,[.4]*3]);o=torch.tensor([.8,.9])
    r=moments(p,q,s,o,[2,1,1],10.,(3,3),ReferenceRaster())
    a=.8+.2*.9;w0=.8/a;w1=.2*.9/a
    assert r['alpha'][1,1].item()==pytest.approx(a,abs=1e-6)
    assert r['layer0_share'][1,1].item()==pytest.approx(w0,abs=1e-6)
    assert r['depth'][1,1].item()==pytest.approx(2**w0*4**w1,rel=1e-6)
    assert r['log_std'][1,1].item()==pytest.approx(np.sqrt(w0*w1)*np.log(2),rel=1e-5)
    assert not r['support'][1,1]
    # Near-opaque surface, second layer's contribution is tiny but not zero.
    o=torch.tensor([.999,.001]);r=moments(p,q,s,o,[2,1,1],10.,(3,3),ReferenceRaster())
    assert r['support'][1,1]
    assert r['layer0_share'][1,1]>.999


def test_similarity_invariant_moments():
    p=torch.tensor([[0.,0.,2.],[0.,0.,4.]]);q=torch.tensor([[1.,0.,0.,0.]]*2);s=torch.tensor([[.2]*3,[.4]*3]);o=torch.tensor([.8,.9])
    a=moments(p,q,s,o,[2,1,1],10.,(3,3),ReferenceRaster())
    b=moments(p*1.25,q,s*1.25,o,[2,1,1],10.,(3,3),ReferenceRaster())
    torch.testing.assert_close(a['alpha'],b['alpha'])
    torch.testing.assert_close(a['depth']*1.25,b['depth'])
    torch.testing.assert_close(a['log_std'],b['log_std'],atol=1e-6,rtol=1e-5)


def raster(d,support=None):
    support=torch.ones_like(d,dtype=torch.bool) if support is None else support
    return dict(depth=d,alpha=torch.ones_like(d),log_std=torch.zeros_like(d),layer0_share=torch.ones_like(d),support=support)


def test_fixed_support_and_screened_candidate():
    h=w=32;d=torch.ones(h,w)*2.;prior=d*1.2
    prior[:, :w//2]*=1.02;prior[:,w//2:]*=.98
    k=torch.tensor(intrinsics(40.,(h,w)),dtype=d.dtype)
    gmask=torch.ones_like(d,dtype=torch.bool);gmask[:4]=False
    r,m=compare(raster(d),raster(prior,gmask),prior,k,'a'*64,solve=True)
    assert r['scale_candidate_admitted'] and r['grade_lost_support']==4*w
    assert r['errors_common']['grade']['median']==0.
    assert r['solver']['guidance_applied']
    assert torch.isfinite(m['solver_target']).all()
    assert m['solver_target'].shape==d.shape
    assert not r['metric_validated']


def test_scale_disagreement_does_not_run_solver():
    d=torch.ones(32,32)*2;prior=d.clone();prior[:16]*=2
    r,m=compare(raster(d),raster(prior),prior,torch.tensor(intrinsics(40.,d.shape),dtype=d.dtype),'a'*64,solve=True)
    assert not r['scale_candidate_admitted'] and r['solver']['reason']=='scale_gate_rejected'
    assert 'solver_target' not in m


def test_empty_support_is_explicit():
    d=torch.ones(32,32)*2;s=torch.zeros_like(d,dtype=torch.bool)
    r,m=compare(raster(d,s),raster(d,s),d,torch.tensor(intrinsics(40.,d.shape),dtype=d.dtype),'a'*64,solve=True)
    assert r['fixed_pairs']==0 and not r['scale_candidate_admitted']
    assert r['errors_common']['grade']['median'] is None


def test_sealed_job_read_only(tmp_path):
    from test_spatial_grade_audit import sealed_job
    from metric_integrity import digest
    # Fixture has too many primitives for the dense reference raster. Render
    # all geometry through the production loader with a contract test backend.
    class FixtureBackend:
        version='fixture-only'
        def __call__(self,p,q,s,o,c,view,K,w,h,**opts):
            v=c[:1].view(1,1,1,3).expand(1,h,w,3)*.95
            return v,torch.full((1,h,w,1),.95),{}
    job,grade,*_=sealed_job(tmp_path);native=job/'native_reference/000000.ply'
    hashes=[digest(x) for x in (native,grade)]
    out=tmp_path/'native-spatial';r=run(job,out,device='cpu',backend=FixtureBackend())
    assert r['status']=='diagnostic_complete' and r['maps_sha256']==digest(out/'maps.npz')
    assert hashes==[digest(x) for x in (native,grade)]
    assert not r['transport_executed'] and not r['geometry_published']
    with pytest.raises(FileExistsError):run(job,out,device='cpu',backend=FixtureBackend())
    native.write_bytes(native.read_bytes()+b'x')
    with pytest.raises(ValueError,match='integrity'):run(job,tmp_path/'tampered',device='cpu',backend=FixtureBackend())


def test_small_region_cannot_authorize_scene_scale():
    d=torch.ones(128,128)*2;prior=d*1.2
    support=torch.zeros_like(d,dtype=torch.bool);support[:16,:64]=True
    r,m=compare(raster(d,support),raster(prior),prior,torch.tensor(intrinsics(100.,d.shape),dtype=d.dtype),'a'*64,solve=True)
    assert r['agreement']['accepted'] and not r['scale_candidate_admitted']
    assert r['scale_gate_reason']=='insufficient_scene_coverage' and 'solver_target' not in m


@pytest.mark.skipif(not torch.cuda.is_available(),reason='requires native CUDA gsplat')
def test_native_cuda_moment_contract():
    from raster_backend import RasterBackend
    from native_spatial import probe_moment_contract
    assert probe_moment_contract(RasterBackend(),'cuda')['status']=='passed'
    p=torch.tensor([[0.,0.,2.],[0.,0.,4.]],device='cuda');q=torch.tensor([[1.,0.,0.,0.]]*2,device='cuda')
    s=torch.tensor([[.2]*3,[.4]*3],device='cuda');o=torch.tensor([.8,.9],device='cuda')
    r=moments(p,q,s,o,[2,1,1],10.,(3,3),RasterBackend())
    a=.8+.2*.9;w0=.8/a;w1=.2*.9/a
    assert r['alpha'][1,1].item()==pytest.approx(a,abs=2e-4)
    assert r['layer0_share'][1,1].item()==pytest.approx(w0,abs=2e-4)
    assert r['depth'][1,1].item()==pytest.approx(2**w0*4**w1,rel=2e-4)
    assert r['log_std'][1,1].item()==pytest.approx(np.sqrt(w0*w1)*np.log(2),rel=2e-3)


def test_signed_probe_reference():
    from native_spatial import probe_moment_contract
    assert probe_moment_contract(ReferenceRaster(),'cpu')['status']=='passed'

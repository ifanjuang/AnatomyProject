import numpy as np
import pytest
torch=pytest.importorskip('torch')
from surface_evidence import surface_evidence
from normal_input import load_aligned_normals
from metric_integrity import digest


def fixture(device='cpu'):
    def t(v):return torch.tensor(v,dtype=torch.float64,device=device)
    K=t([[100,4,32],[0,120,31],[0,0,1]])
    p=t([[0,0,2],[0,0,2],[0,0,2]])
    s=t([[.02,.02,.005],[.15,.15,.8],[.02,.02,2]])
    q=t([[1,0,0,0]]*3)
    d=torch.full((63,65),2.,device=device,dtype=p.dtype)
    return p,s,q,d,K


def test_perspective_plane_and_thickness():
    p,s,q,d,K=fixture(); y,x=torch.meshgrid(torch.arange(63,dtype=d.dtype),torch.arange(65,dtype=d.dtype),indexing='ij')
    d=1/(.5+.002*(x-32)-.001*(y-31))
    r=surface_evidence(p,s,q,d,K,batch=1)
    expected=torch.tensor([-.2,.112,-.5],dtype=d.dtype);expected/=expected.norm()
    torch.testing.assert_close(r['depth_normal'][0],expected)
    assert r['sigma_normal_m'][0]>0
    assert r['relative_axial_support'][1]>.79
    assert r['support_crosses_camera'].tolist()==[False,False,True]
    assert not r['footprint_bound_valid'][2]
    assert torch.isnan(r['external_normal']).all()
    for k,v in r.items():torch.testing.assert_close(v,surface_evidence(p,s,q,d,K,batch=3)[k],equal_nan=True)


def test_single_pixel_jump_large_footprint_and_invalid():
    p,s,q,d,K=fixture();s[0]=torch.tensor([.18,.18,.005]);d[33,37]=3
    r=surface_evidence(p[:1],s[:1],q[:1],d,K)
    assert r['footprint_bound_valid'][0]
    assert r['footprint_max_log_jump_bound'][0]>.4
    d[33,37]=float('nan');r=surface_evidence(p[:1],s[:1],q[:1],d,K)
    assert r['footprint_missing_bound'][0]==1


def test_curvature_and_external_disagreement_separate():
    p,s,q,d,K=fixture();p,s,q=p[:1],s[:1],q[:1];s[0]=torch.tensor([.08,.08,.005]);x=torch.arange(65,dtype=d.dtype)-32;d[:]=2+.001*x.square()
    ext=torch.zeros((*d.shape,3),dtype=d.dtype);ext[...,0]=1
    r=surface_evidence(p,s,q,d,K,normal_map=ext,normal_uncertainty=torch.full_like(d,.25))
    assert r['external_normal_uncertainty'][0]==.25
    assert r['depth_normal_dispersion'][0]>0
    assert r['footprint_max_log_jump_bound'][0]>0
    assert r['normal_source_angle_deg'][0]>89
    assert r['external_normal_samples'][0]>0
    ext[:]=float('nan');r=surface_evidence(p,s,q,d,K,normal_map=ext)
    assert torch.isnan(r['normal_source_angle_deg']).all()
    assert r['depth_normal_samples'][0]>0


def test_contract(tmp_path):
    image=tmp_path/'rgb.png';image.write_bytes(b'fixed image')
    file=tmp_path/'normals.npz';n=np.zeros((3,4,3),np.float32);n[...,2]=-1;n[0,0]=0
    np.savez(file,normals=n,image_sha256=digest(image),normal_convention='camera_xyz_aligned',uncertainty=np.full((3,4),.25,np.float32))
    normals,u,report=load_aligned_normals(file,image,(3,4))
    assert np.isnan(normals[0,0]).all() and report['valid_fraction']==11/12
    assert np.isnan(u[0,0]) and u[1,1]==.25
    image.write_bytes(b'other image')
    with pytest.raises(ValueError,match='digest'):load_aligned_normals(file,image,(3,4))


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_device_parity():
    a=fixture();r=surface_evidence(*a);g=surface_evidence(*(v.cuda() for v in a))
    for k,v in r.items():torch.testing.assert_close(v,g[k].cpu(),atol=2e-5,rtol=2e-5,equal_nan=True)


def test_pyramid_conservative_bounds_odd_grid():
    from surface_evidence import _pyramid,_query
    torch.manual_seed(12)
    edge=torch.rand(13,17);valid=torch.rand(13,17)>.2
    lo=torch.randint(0,13,(64,2));hi=lo+torch.randint(0,14,(64,2));hi[:,0].clamp_(max=16);hi[:,1].clamp_(max=12)
    result=_query(_pyramid(valid,edge),lo,hi)
    for i,((x0,y0),(x1,y1)) in enumerate(zip(lo.tolist(),hi.tolist())):
        assert result[i,0]>=edge[y0:y1+1,x0:x1+1].max()
        assert bool(result[i,1])>=bool((~valid[y0:y1+1,x0:x1+1]).any())


def test_subpixel_normal_dispersion_unknown():
    p,s,q,d,K=fixture();s[0]=.00001
    r=surface_evidence(p[:1],s[:1],q[:1],d,K)
    assert r['depth_normal_samples'][0]==1
    assert torch.isnan(r['depth_normal_dispersion'][0])
    assert torch.isnan(r['gs_normal'][0]).all()

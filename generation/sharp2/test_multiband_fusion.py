import pytest
import torch
import numpy as np
from multiband_fusion import fuse_multiband
from human_depth import load_guidance
from metric_integrity import digest


def fixture(device='cpu'):
    d=torch.full((32,40),2.,device=device);d[:,20:]=4.
    K=d.new_tensor([[100,0,19.5],[0,100,15.5],[0,0,1]])
    return d,K


def test_identity_and_discontinuity():
    d,K=fixture();a=torch.ones_like(d)
    out,r=fuse_multiband(d,d*3,a,K)
    torch.testing.assert_close(out,d);assert r['relative_scale']==pytest.approx(1/3)
    h=d.clone();h[8:24,4:16]*=1.05
    out,r=fuse_multiband(d,h,a,K)
    assert out[16,10]>d[16,10];torch.testing.assert_close(out[:,20:],d[:,20:])
    a[:4]=0;d[0,0]=float('nan');out,r=fuse_multiband(d,h,a,K)
    torch.testing.assert_close(out[:4],d[:4],equal_nan=True)
    assert r['max_log_correction']<=.20+1e-6


def test_normal_constraint_and_contract(tmp_path):
    d,K=fixture();d.fill_(2);a=torch.ones_like(d)
    n=torch.zeros((*d.shape,3));n[...,2]=-1
    out,r=fuse_multiband(d,d,a,K,normals=n)
    torch.testing.assert_close(out,d);assert r['normal_edges']>0
    n[...,0]=.3
    out,r=fuse_multiband(d,d,a,K,normals=n)
    assert r['max_normal_log_correction']>0
    assert r['max_normal_log_correction']<=.02+1e-6
    n[:]=float('nan');out,r=fuse_multiband(d,d,a,K,normals=n)
    torch.testing.assert_close(out,d);assert r['normal_edges']==0
    p=tmp_path/'image';p.write_bytes(b'rgb');q=tmp_path/'guidance.npz'
    np.savez(q,depth=d.numpy(),alpha=a.numpy(),normals=n.numpy(),normal_convention='camera_xyz_aligned',convention='camera_z_m_aligned',image_sha256=digest(p))
    out,r=load_guidance(q,p,d.numpy(),100,fusion='multiband');np.testing.assert_allclose(out,d.numpy());assert r['fusion']=='graph_multiband_v1'


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    d,K=fixture();h=d.clone();h[8:24,4:16]*=1.05;a=torch.ones_like(d)
    x,_=fuse_multiband(d,h,a,K);y,_=fuse_multiband(d.cuda(),h.cuda(),a.cuda(),K.cuda());torch.testing.assert_close(x,y.cpu())

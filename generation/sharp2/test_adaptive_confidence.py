import numpy as np
import pytest

torch=pytest.importorskip('torch')
from adaptive_confidence import footprint_confidence, rank_candidates


def sample(device='cpu',dtype=torch.float32):
    def t(v): return torch.tensor(v,device=device,dtype=dtype)
    K=t([[100,0,15],[0,100,15],[0,0,1]])
    xyz=t([[-.12,0,2],[0,0,2],[.12,0,4],[-.18,0,3],[0,0,-1],[0,0,2]])
    s=t([[.02,.02,.005]]*5+[[.3,.3,.01]])
    q=t([[1,0,0,0]]*6)
    d=torch.full((31,31),2.,device=device,dtype=dtype); d[:,16:]=4
    return xyz,s,q,d,K


def test_depth_step_mismatch_and_large_footprint():
    xyz,s,q,d,K=sample()
    r=footprint_confidence(xyz,s,q,d,K,batch=2)
    assert r['footprint_status'].tolist()==[4,2,4,3,0,1]
    assert r['geometric_confidence'][[1,3,4,5]].eq(0).all()
    priority=rank_candidates(r,torch.tensor([1.,1,0,1,1,1]),torch.ones(6))
    assert (priority>0).tolist()==[True,False,False,False,False,False]


def test_sloped_plane_and_hole():
    p,s,q,d,K=sample(dtype=torch.float64)
    x=torch.arange(31,dtype=d.dtype); d[:]=1/(.5+.003*(x-15))
    p=p[1:2]; s=s[1:2]; q=q[1:2]
    r=footprint_confidence(p,s,q,d,K)
    assert r['footprint_status'].item()==4
    assert r['plane_error'].item()<1e-10
    d[15,15]=float('nan')
    assert footprint_confidence(p,s,q,d,K)['footprint_status'].item()==1


def test_camera_and_invalid_parameters():
    p,s,q,d,K=sample(); q[0]=0
    assert footprint_confidence(p,s,q,d,K)['footprint_status'][0].item()==0
    with pytest.raises(ValueError): footprint_confidence(p,s,q,d,K,batch=0)
    K[0,0]=-1
    with pytest.raises(ValueError): footprint_confidence(p,s,q,d,K)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_cpu_parity():
    args=sample(); a=footprint_confidence(*args,batch=3); b=footprint_confidence(*(v.cuda() for v in args),batch=2)
    for k in a: torch.testing.assert_close(a[k],b[k].cpu(),atol=2e-5,rtol=2e-5,equal_nan=True)


def test_rotated_anisotropic_footprint_and_batch_invariance():
    p,s,q,d,K=sample(dtype=torch.float64)
    p=p[:2].clone(); p[:,:2]=0; p[:,0]=-.02
    s=s[:2].clone(); s[:]=torch.tensor([.06,.001,.001],dtype=s.dtype)
    q=q[:2].clone(); q[1]=torch.tensor([2**-.5,0,0,2**-.5],dtype=q.dtype)
    r=footprint_confidence(p,s,q,d,K,batch=1)
    assert r['footprint_status'].tolist()==[2,4]
    assert abs(r['projected_extent_px'][0]-6)<1e-6
    for k,v in r.items():
        torch.testing.assert_close(v,footprint_confidence(p,s,q,d,K,batch=2)[k],equal_nan=True)

import numpy as np
import torch
import pytest
from scipy.spatial.transform import Rotation
from guarded_ray import GuardedRay
from hybrid_transport import transport as reference
from hybrid_transport_torch import TorchGuardedRay,transport,_quaternion
from adaptive_confidence import _rotation
from test_hybrid_transport import data,cov


def test_quat_halfturn_and_random():
    mat=np.concatenate((np.eye(3)[None],Rotation.from_rotvec(np.eye(3)*np.pi).as_matrix(),Rotation.random(128,random_state=8).as_matrix()))
    q=_quaternion(torch.tensor(mat));torch.testing.assert_close(_rotation(q),torch.tensor(mat),atol=1e-14,rtol=1e-14)


def test_warp_reference_parity_mask_and_skew():
    y,x=np.mgrid[:61,:63];r=2+.001*x+.002*y;t=r*(1.02+.0005*x-.0003*y);r[20:30,30:40]=np.nan
    k=np.array([[80.,4.,31.3],[0,78.,30.4],[0,0,1.]])
    w=GuardedRay(r,t,k);rng=np.random.default_rng(42);p=rng.uniform(-.6,.6,(400,3));p[:,2]+=2
    p=np.concatenate((p,[[0,0,-1],[np.nan,1,1],[0.,0.,0.],[8,0,1]]))
    ref=w.differential(p); got=TorchGuardedRay(w,'cpu').differential(torch.tensor(p))
    np.testing.assert_allclose(got[0].numpy(),ref[0],rtol=1e-13,atol=1e-13)
    np.testing.assert_allclose(got[1].numpy(),ref[1],rtol=1e-12,atol=1e-12)
    np.testing.assert_array_equal(got[2].numpy(),ref[2])


@pytest.mark.parametrize('device',['cpu','cuda'])
def test_transport_parity_and_chunk(device):
    if device=='cuda' and not torch.cuda.is_available():pytest.skip('CUDA unavailable')
    r=np.full((128,128),2.);w=GuardedRay(r,r*1.1,128);p,s,q=data()
    rng=np.random.default_rng(5);p=np.concatenate((p,np.column_stack((rng.uniform(-.2,.2,(128,2)),rng.uniform(1.95,2.1,128)))))
    s=np.concatenate((s,rng.uniform(.005,.08,(128,3))));q=np.concatenate((q,Rotation.random(128,random_state=4).as_quat()[:,[3,0,1,2]]));p[-1,2]=-1
    a=reference(w,p,s,q);warp=TorchGuardedRay(w,device);t=[torch.tensor(x,device=device) for x in (p,s,q)]
    b=transport(warp,*t,chunk=32); c=transport(warp,*t,chunk=7)
    for result in (b,c):
        np.testing.assert_array_equal(a[3]['status'],result[3]['status'].cpu().numpy());np.testing.assert_allclose(a[0],result[0].cpu().numpy(),rtol=1e-10,atol=1e-11)
        np.testing.assert_allclose(cov(*a[1:3]),cov(*(x.cpu().numpy() for x in result[1:3])),rtol=1e-9,atol=1e-11)
        for key in ('nonlinearity','moment_disagreement'):
            np.testing.assert_allclose(a[3][key],result[3][key].cpu().numpy(),rtol=1e-8,atol=1e-10,equal_nan=True)
        assert all(x.device.type==device for x in result[:3]);assert result[3]['status'].device.type==device


def test_identity_bit_exact_fp32_and_empty():
    d=np.ones((32,32));p,s,q=[torch.tensor(x,dtype=torch.float32) for x in data()];w=TorchGuardedRay(GuardedRay(d,d,32),'cpu');a=transport(w,p,s,q)
    assert a[3]['status'].tolist()==[0,0,0]
    for x,y in zip(a[:3],(p,s,q)):assert torch.equal(x,y)
    e=transport(w,p[:0],s[:0],q[:0]);assert e[0].shape==(0,3)

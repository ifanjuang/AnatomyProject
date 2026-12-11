import numpy as np
import torch
import pytest
from multisource_job import G
from jacobian_audit import audit
from hybrid_transport_torch import TorchGuardedRay,transport
from guarded_ray import GuardedRay


def sample(device='cpu'):
    p=torch.tensor([[[.05,.03,2.],[-.04,.02,2.]]],device=device)
    s=torch.tensor([[[.035,.035,.01],[.03,.03,.03]]],device=device)
    q=torch.tensor([[[1.,0.,0.,0.]]*2],device=device)
    return G(p,s,q,torch.zeros_like(p),torch.full((1,2),.9,device=device))


@pytest.mark.parametrize('device',['cpu','cuda'])
def test_audit_affine_covariance_and_normal_proxy(device):
    if device=='cuda' and not torch.cuda.is_available():pytest.skip('CUDA unavailable')
    g=sample(device);r=np.full((64,64),2,np.float32);t=r*1.05;a=np.ones_like(r)
    warp=TorchGuardedRay(GuardedRay(r,t,64.),device)
    p,s,q,info=transport(warp,g.mean_vectors[0],g.singular_values[0],g.quaternions[0],strength=.5)
    assert (info['status']==1).all()
    h=g._replace(mean_vectors=p[None],singular_values=s[None],quaternions=q[None])
    report,m=audit(g,h,r,t,a,64.,.5,chunk=1)
    assert report['changed_rows']==2 and report['normal_proxy_rows']==1
    np.testing.assert_allclose(m['covariance_vs_jacobian_min'],1,atol=2e-6)
    np.testing.assert_allclose(m['covariance_vs_jacobian_max'],1,atol=2e-6)
    assert np.isfinite(m['normal_thickness_ratio'][0]) and np.isnan(m['normal_thickness_ratio'][1])
    assert (m['determinant']>0).all()
    assert m['center_residual_relative'].max()<1e-6


def test_unchanged_and_actual_moment_distortion():
    g=sample();r=np.full((64,64),2,np.float32);a=np.ones_like(r)
    report,m=audit(g,g,r,r,a,64.,.5)
    assert report['changed_rows']==0 and np.isnan(m['determinant']).all()
    s=g.singular_values.clone();s[0,0,2]*=2
    report,m=audit(g,g._replace(singular_values=s),r,r,a,64.,.5)
    assert report['changed_rows']==1
    assert m['determinant'][0]==1 and m['actual_volume_ratio'][0]==pytest.approx(2)
    assert m['normal_thickness_ratio'][0]==pytest.approx(2)
    assert m['covariance_vs_jacobian_max'][0]==pytest.approx(2)
    assert np.isnan(m['determinant'][1])

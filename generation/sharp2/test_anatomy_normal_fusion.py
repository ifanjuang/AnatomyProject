import torch
from anatomy_normal_fusion import integrate
from surface_evidence import _depth_fields


def scene(n=64):
    y,x=torch.meshgrid(torch.arange(n,dtype=torch.float64),torch.arange(n,dtype=torch.float64),indexing='ij')
    z=torch.full_like(x,2.);a=((x>5)&(x<n-6)&(y>5)&(y<n-6)).to(z.dtype)
    K=z.new_tensor([[n,0,(n-1)/2],[0,n,(n-1)/2],[0,0,1]])
    target=z*torch.exp(.003*torch.exp(-((x-n*.5)**2+(y-n*.5)**2)/(n*.13)**2))
    _,_,normals=_depth_fields(target,K,.08)
    return z,a,K,target,normals


def test_normal_geometry_and_subject_guard():
    z,a,K,d,n=scene();m,r=integrate(d,z,a,K,n)
    assert r['status']=='diagnostic_candidate',r['reason']
    assert r['improved_stencils']>0 and r['remaining_conflicts']==0
    assert torch.isnan(m['hybrid'][a==0]).all()
    assert (m['hybrid'][a==1]-m['sapiens'][a==1]).abs().max()<=r['max_axial_displacement_relative_units']+1e-12
    assert not r['metric_validated']
    v=a==1
    rmse=lambda q:float(((q[v]-d[v])**2).mean().sqrt())
    assert rmse(m['hybrid'])<rmse(m['dp2_band'])<rmse(m['sapiens'])


def test_unknown_normals_and_scale_rejection():
    z,a,K,d,n=scene();m,r=integrate(d,z,a,K,torch.full_like(n,float('nan')))
    assert r['changed_pixels']==0 and r['reason']=='no_corroborated_normals'
    torch.testing.assert_close(m['hybrid'],m['sapiens'],equal_nan=True)
    d[:,32:]*=2
    m,r=integrate(d,z,a,K,n);assert r['reason']=='prior_rejected'
    torch.testing.assert_close(m['hybrid'],m['sapiens'],equal_nan=True)


def test_constant_depth_identity():
    z,a,K,_,_=scene();n=torch.zeros((*z.shape,3),dtype=z.dtype);n[...,2]=-1
    m,r=integrate(z,z,a,K,n);assert r['changed_pixels']==0
    torch.testing.assert_close(m['hybrid'],m['sapiens'],equal_nan=True)

import numpy as np
import pytest
import torch
from adaptive_split import plan
from geometry_sampler import GeometrySampler
from surface_evidence import _depth_fields
from topology_moments import split
from test_topology_moments import state,moments


def scene(curvature, *, size=128, scale=1., device='cpu', hole=False):
    s=state(1);s['means']*=scale;s['scales']*=scale
    f=600.*size/128
    y=(torch.arange(size,device=device,dtype=torch.float64)-(size-1)/2)/f
    d=(2*scale/(1+curvature*y[:,None]**2)).expand(size,size).clone()
    if hole:d[:]=float('nan')
    K=torch.tensor([[f,0,(size-1)/2],[0,f,(size-1)/2],[0,0,1.]],device=device,dtype=d.dtype)
    _,_,n=_depth_fields(d,K,.05)
    return s,GeometrySampler(d,[[1,0,0],[0,1,0]],normals=n,jump=.05,normal_angle=25.),K

@pytest.mark.parametrize('curvature,expected',[(2,.625),(8,.5),(12,.25)])
def test_direction_and_fraction(curvature,expected):
    s,sm,K=scene(curvature);n=np.array([[0,0,-1.]])
    direction,f=plan(s,[0],n,sm,K)[0]
    # The long axis is X, but curvature is along Y.
    np.testing.assert_allclose(np.abs(direction),[0,1,0],atol=1e-8)
    assert f==expected
    a=split(s,[0],n,fraction=f,directions=direction[None],start_id=1)['add']
    for x,y in zip(moments(s),moments(a)):np.testing.assert_allclose(x,y,rtol=3e-5,atol=1e-8)

@pytest.mark.parametrize('curvature,hole',[(0,False),(8,True),(60,False)])
def test_no_reliable_probe(curvature,hole):
    s,sm,K=scene(curvature,hole=hole)
    assert plan(s,[0],np.array([[0,0,-1.]]),sm,K)==[None]

def test_scale_resolution_and_normal_axis_invariance():
    results=[]
    for scale,size,sign in [(1.,128,-1),(10.,256,1),(.1,128,1)]:
        s,sm,K=scene(8,scale=scale,size=size)
        direction,f=plan(s,[0],np.array([[0,0,sign]]),sm,K)[0]
        results.append((np.abs(direction),f))
    for direction,f in results:
        np.testing.assert_allclose(direction,results[0][0],atol=1e-8);assert f==results[0][1]

def test_custom_direction_rejects_non_tangent():
    with pytest.raises(ValueError,match='tangent'):
        split(state(1),[0],np.array([[0,0,1.]]),directions=np.array([[0,0,1.]]),start_id=1)

@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    n=np.array([[0,0,-1.]])
    a,sm,K=scene(8);b,gm,G=scene(8,device='cuda')
    x,f=plan(a,[0],n,sm,K)[0];y,g=plan(b,[0],n,gm,G)[0]
    np.testing.assert_allclose(np.abs(x),np.abs(y));assert f==g

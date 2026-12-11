import math
import pytest
import torch
from local_lm import local_lm
D=torch.float64

def test_color_composition():
    a=torch.tensor([[.4,.7],[.8,.2],[.1,.9]],dtype=D)
    w=torch.stack((a[:,0],(1-a[:,0])*a[:,1]),dim=1)
    bg=(1-a[:,0])*(1-a[:,1]); b=torch.tensor([.1,.2,.3],dtype=D)
    x=torch.full((6,),.4,dtype=D); target=x+torch.tensor([.08,-.06,.02,-.03,.04,.05],dtype=D)
    def render(p): return (w@p.reshape(2,3)+bg[:,None]*b).flatten()
    def residual(p): return render(p)-render(target)
    j=torch.autograd.functional.jacobian(residual,x)
    original=x.clone()
    result=local_lm(x,residual(x),j,residual,guard=lambda p: bool(((p>=0)&(p<=1)).all()))
    assert result.accepted and result.evaluations==1 and result.loss_after<result.loss_before*0.001
    assert torch.equal(original,x)

def test_reject_guard_no_render():
    x=torch.zeros(1,dtype=D)
    def forbidden(p): pytest.fail('render called')
    z=local_lm(x,torch.ones_like(x),torch.eye(1,dtype=D),forbidden,guard=lambda p:False)
    assert not z.accepted and z.evaluations==0 and torch.equal(z.x,x)

def test_bad_model_rollback():
    x=torch.zeros(1,dtype=D); r=torch.ones_like(x)
    z=local_lm(x,r,torch.eye(1,dtype=D),lambda p: r-p,guard=lambda p:True)
    assert not z.accepted and z.evaluations==4 and torch.equal(z.x,x)

def test_rank_deficient():
    x=torch.zeros(2,dtype=D); j=torch.ones((1,2),dtype=D)
    f=lambda p: j@p-1
    z=local_lm(x,f(x),j,f,guard=lambda p:True)
    assert z.accepted and z.loss_after<z.loss_before

def test_stationary():
    x=torch.zeros(1,dtype=D); j=torch.zeros((1,1),dtype=D)
    z=local_lm(x,x,j,lambda p:p,guard=lambda p:True)
    assert not z.accepted and z.evaluations==0

def test_nonfinite_rollback():
    x=torch.zeros(1,dtype=D)
    z=local_lm(x,torch.ones_like(x),torch.eye(1,dtype=D),lambda p:p*float('nan'),guard=lambda p:True)
    assert not z.accepted and torch.equal(z.x,x)

def test_radius():
    x=torch.zeros(1,dtype=D); f=lambda p:p-100
    z=local_lm(x,f(x),torch.eye(1,dtype=D),f,guard=lambda p:True,trust_radius=.1)
    assert z.accepted and torch.allclose(z.x,torch.tensor([.1],dtype=D))

def test_validation():
    x=torch.zeros(1,dtype=D)
    with pytest.raises(ValueError): local_lm(x,x,torch.eye(1,dtype=D),lambda p:p,guard=lambda p:True,damping=float('nan'))
    with pytest.raises(ValueError): local_lm(x,x,torch.eye(2,dtype=D),lambda p:p,guard=lambda p:True)

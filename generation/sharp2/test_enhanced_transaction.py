from collections import namedtuple
import numpy as np
import torch
import pytest
from enhanced_transaction import apply, eligible, select, srgb_to_linear
G=namedtuple('G','mean_vectors singular_values quaternions colors opacities')

def sample():
    p=torch.tensor([[[0.,0.,2.],[0.,0.,3.],[.30,0.,2.]]]); s=torch.full_like(p,.015)
    q=torch.tensor([[[1.,0.,0.,0.]]]).expand(1,3,4).clone()
    return G(p,s,q,torch.full_like(p,.25),torch.full((1,3),.9))

def test_finite_support_rejects_protected_neighbor_and_hidden():
    g=sample(); r=np.full((64,64),2,np.float32); a=np.ones_like(r)
    assert eligible(g,r,a,64.).tolist()==[True,False,True]
    a[31,33]=0
    assert eligible(g,r,a,64.).tolist()==[False,False,True]

def test_linear_color():
    assert srgb_to_linear(np.array([0,128,255],np.uint8))==pytest.approx([0,.21586,1],abs=1e-5)

@pytest.mark.parametrize('bad',[False,True])
@pytest.mark.parametrize('mode',['similarity','hybrid','hybrid-torch'])
def test_end_to_end_mock_raster(bad,mode):
    g=sample(); r=np.full((64,64),2,np.float32); t=r*1.05; a=np.ones_like(r); rgb=np.full((64,64,3),137,np.uint8)
    def render(p,q,s,o,c,V,K,w,h,**kw):
        assert kw['render_mode']=='RGB+ED'; assert K[0,0,2]==32
        rr=torch.ones((1,h,w,4)); rr[...,:3]=.25 if not bad or p[0,2]==2 else .75
        rr[...,3]=p[0,2]
        return rr,torch.ones((1,h,w,1)),{}
    result,report=apply(g,r,t,a,rgb,64.,backend=render,transport_mode=mode)
    assert report['status']==('rollback' if bad else 'accepted')
    assert g.mean_vectors[0,0,2]==2
    assert torch.equal(result.mean_vectors[:,1],g.mean_vectors[:,1])
    if bad: assert result is g
    else: assert result.mean_vectors[0,0,2]>2

def test_select_requires_gain_and_attenuates():
    def evaluate(x):return dict(mse=.01 if x<=.25 else .1,mae=.1,gradient_mae=.1,depth_fixed_log_error=.1-x*.01,protected_depth_error=0.,alpha_mean=.95,opaque_fraction=.8)
    x,r=select(0.,lambda s:s,evaluate,'test')
    assert x==.25 and r['status']=='accepted' and len(r['attempts'])==2
    x,r=select(0.,lambda s:0.,evaluate,'test')
    assert x==0 and r['status']=='rollback'

def test_invalid_raster_is_not_published():
    g=sample(); r=np.full((64,64),2,np.float32); t=r*1.05; a=np.ones_like(r); rgb=np.full((64,64,3),137,np.uint8)
    def render(p,q,s,o,c,V,K,w,h,**kw):
        rr=torch.ones((1,h,w,4)); rr[...,:3]=.25; rr[...,3]=p[0,2]
        if p[0,2]!=2:rr[...,0]=float('nan')
        return rr,torch.ones((1,h,w,1)),{}
    result,report=apply(g,r,t,a,rgb,64.,backend=render)
    assert result is g and report['status']=='rollback'
    assert all(x['reasons']==['evaluation_failed'] for x in report['attempts'])

def test_no_full_admission_never_calls_renderer():
    g=sample(); r=np.full((64,64),2,np.float32); a=np.zeros_like(r)
    result,report=apply(g,r,r,a,np.zeros((64,64,3),np.uint8),64.,backend=lambda *a,**k:pytest.fail('render called'))
    assert result is g and report['reason']=='no_full_admission'

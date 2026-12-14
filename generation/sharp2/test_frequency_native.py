"""Opt-in native CUDA parity probe. Synthetic three-GS fixture only.

The one-hot RGB forward pass provides independent per-row contribution weights
for this fixture, not a reconstruction-quality or geometry qualification.
"""
import pytest
import torch

from contribution_weights import attribute_features
from frequency_evidence import analyze
from split_detail import residual_tensors


@pytest.mark.skipif(not torch.cuda.is_available(),reason='requires native CUDA')
@pytest.mark.parametrize('mode',['classic','antialiased'])
@pytest.mark.parametrize('packed',[False,True])
def test_native_frequency_oracle(mode,packed):
    from raster_backend import RasterBackend
    backend=RasterBackend()
    d='cuda'; h,w=35,47
    m=torch.tensor([[0.,0.,2.],[.04,.02,2.4],[100.,0.,2.]],device=d)
    q=torch.tensor([[1.,0.,0.,0.]]*3,device=d)
    s=torch.tensor([[.19,.13,.06],[.12,.18,.07],[.1,.1,.1]],device=d)
    o=torch.tensor([.9,.75,.9],device=d)
    v=torch.eye(4,device=d)[None]
    k=torch.tensor([[[80.,0.,w/2],[0.,80.,h/2],[0.,0.,1.]]],device=d)
    def render(c):
        rgb,a,_=backend(m,q,s,o,c,v,k,w,h,packed=packed,
                        rasterize_mode=mode,render_mode='RGB')
        return rgb[0],a[0,...,0]
    with torch.no_grad():
        weights,alpha=render(torch.eye(3,device=d))
        torch.testing.assert_close(weights.sum(-1),alpha,rtol=2e-4,atol=2e-5)
        assert not bool(weights[...,2].any())
        assert bool((weights[...,0]*weights[...,1]>0).any())
    c=torch.full((3,3),.4,device=d)
    target=(.5+.25*torch.sin(torch.arange(w,device=d)*.7))[None,:,None].expand(h,w,3)
    mask=torch.ones((h,w),dtype=torch.bool,device=d)
    mask[:2]=False
    out=analyze(render,c,target,mask)
    with torch.no_grad():
        rgb,_=render(c)
        tb=residual_tensors(target,torch.zeros_like(target),mask)
        rb=residual_tensors(rgb,torch.zeros_like(rgb),mask)
        eb=residual_tensors(target,rgb,mask)
        for actual,(radius,t,valid),(_,r,_),(_,e,_) in zip(out['bands'],tb,rb,eb):
            ww=(weights*valid[...,None]).double()
            f=torch.cat((t,r,e),0).permute(1,2,0).double()
            mass=ww.sum((0,1))
            oracle=torch.einsum('hwn,hwf->nf',ww,f)
            expected=oracle[:2]/mass[:2,None]
            got=torch.cat([actual['target_tensor'],actual['render_tensor'],
                           actual['residual_tensor']],1)
            assert actual['radius_px']==radius
            assert actual['supported'].tolist()==[True,True,False]
            assert torch.isnan(got[2]).all()
            torch.testing.assert_close(actual['visible_mass'].double(),mass.cpu(),
                                       rtol=2e-3,atol=1e-4)
            torch.testing.assert_close(got[:2].double(),expected.cpu(),
                                       rtol=2e-3,atol=1e-5)
    torch.cuda.synchronize()

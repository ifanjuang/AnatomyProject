import numpy as np
import pytest
import torch

from contribution_weights import attribute_features
from frequency_evidence import analyze


def fixture(axis=0, size=48, dtype=torch.float32):
    x = .5 + .35*torch.sin(torch.arange(size, dtype=dtype)*.65)
    a = (x[None, :] if axis == 0 else x[:, None]).expand(size, size)
    target = a[..., None].expand(size, size, 3).contiguous()
    colors = torch.tensor([[.5, .5, .5], [.5, .5, .5], [.5, .5, .5]], dtype=dtype)
    mask = torch.ones((size, size), dtype=torch.bool)
    weights = torch.zeros((size, size, 3), dtype=dtype)
    weights[..., 0] = .6
    weights[..., 1] = .2
    # row 2 is completely occluded
    def render(c):
        return weights @ c + .1, weights.sum(-1)
    return render, colors, target, mask


@pytest.mark.parametrize('axis',[0,1])
@pytest.mark.parametrize('dtype',[torch.float32,torch.float64])
def test_directional_evidence_and_occlusion(axis,dtype):
    render, colors, target, mask = fixture(axis,dtype=dtype)
    before = colors.clone()
    out = analyze(render, colors, target, mask)
    assert out['status'] == 'diagnostic_only'
    assert not out['geometry_published'] and not out['F_ready']
    assert [b['radius_px'] for b in out['bands']] == [1,2,4]
    b = out['bands'][0]
    assert b['supported'].tolist() == [True, True, False]
    assert b['visible_mass'][2] == 0
    assert torch.isnan(b['target_tensor'][2]).all()
    assert torch.isnan(b['positive_trace_gap'][2])
    # FP32 matrix-product backward accumulates 1764 pixel terms. Compare
    # each row to an independent analytical mass, not another rounded sum.
    tol = 5e-5 if dtype == torch.float32 else 1e-10
    expected = torch.tensor([.6,.2,0.],dtype=dtype)*b['valid_pixels']
    torch.testing.assert_close(b['visible_mass'],expected,rtol=tol,atol=1e-10)
    torch.testing.assert_close(b['target_tensor'][0],b['target_tensor'][1],rtol=tol,atol=1e-10)
    assert b['target_tensor'][0,2*axis] > .001
    assert b['target_tensor'][0,2*(1-axis)] < 1e-10
    assert b['positive_trace_gap'][0] > .001
    torch.testing.assert_close(colors,before)
    assert not colors.requires_grad and colors.grad is None


def test_exact_render_has_no_frequency_deficit():
    render, colors, _, mask = fixture()
    target, _ = render(colors)
    out = analyze(render,colors,target,mask)
    for b in out['bands']:
        torch.testing.assert_close(b['positive_trace_gap'][:2],torch.zeros(2))
        torch.testing.assert_close(b['residual_tensor'][:2],torch.zeros((2,3)))


def test_mask_boundary_excludes_outside_detail():
    render, colors, target, mask = fixture()
    mask[:] = False
    mask[8:40,8:40] = True
    target[mask] = .5
    a = analyze(render,colors,target,mask)
    for b in a['bands']:
        assert b['valid_pixels'] == (32-6*b['radius_px'])**2
        assert b['positive_trace_gap'][0] < 1e-10
        assert b['residual_tensor'][0].abs().max() < 1e-10


def test_too_little_support_is_not_preserve():
    render, colors, target, mask = fixture()
    mask[:] = False
    mask[20:23,20:23] = True
    out = analyze(render,colors,target,mask)
    assert out['status']=='insufficient_support' and out['bands']==[]


def test_feature_signed_oracle_and_conservation():
    c = torch.zeros((2,3),requires_grad=True)
    w = torch.tensor([[[.3,.5],[.7,0.]],[[0.,.9],[.1,.2]]])
    rgb = w @ c
    alpha = w.sum(-1)
    f = torch.tensor([[[-1.,2.,3.,4.],[1.,2.,0.,4.]],
                      [[-2.,1.,0.,3.],[.5,1.,2.,0.]]])
    m = torch.tensor([[True,False],[True,True]])
    mass, val = attribute_features(rgb,alpha,c,f,m,torch)
    torch.testing.assert_close(mass,(w*m[...,None]).sum((0,1)))
    torch.testing.assert_close(val,torch.einsum('hwn,hwf->nf',w*m[...,None],f))
    assert c.grad is None


def test_bad_alpha_and_cross_channel_rejected():
    render, colors, target, mask = fixture()
    def bad_alpha(c):
        rgb, a = render(c)
        return rgb, a*.5
    with pytest.raises(RuntimeError,match='alpha mass'):
        analyze(bad_alpha,colors,target,mask)
    def bad_channels(c):
        rgb,a = render(c)
        return rgb[..., [1,2,0]],a
    with pytest.raises(RuntimeError):
        analyze(bad_channels,colors,target,mask)


@pytest.mark.parametrize('kind',['budget','row_budget','empty','nan','dtype'])
def test_invalid_inputs(kind):
    render, colors,target,mask = fixture()
    kwargs = {}
    if kind=='budget': kwargs['max_pixels']=1
    if kind=='row_budget': kwargs['max_rows']=1
    if kind=='empty': mask[:] = False
    if kind=='nan': target[0,0,0]=float('nan')
    if kind=='dtype': target=target.double()
    with pytest.raises(ValueError):
        analyze(render,colors,target,mask,**kwargs)


def test_row_permutation_preserves_evidence():
    render, colors,target,mask = fixture()
    a=analyze(render,colors,target,mask)
    order=torch.tensor([2,0,1])
    inverse=torch.argsort(order)
    def permuted(c):
        return render(c[inverse])
    b=analyze(permuted,colors[order],target,mask)
    for x,y in zip(a['bands'],b['bands']):
        torch.testing.assert_close(x['visible_mass'][order],y['visible_mass'])
        torch.testing.assert_close(x['target_tensor'][order],y['target_tensor'],equal_nan=True)

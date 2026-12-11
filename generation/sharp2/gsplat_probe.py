"""Opt-in GPU test; may trigger compilation by gsplat. No package installation."""
import json, os, sys

def probe(require_sparse=False, reference_output=None, compare_reference=None):
    import torch, gsplat
    from raster_backend import RasterBackend
    rasterization = RasterBackend()
    import shutil
    from torch.utils.cpp_extension import CUDA_HOME
    print(json.dumps({"torch":torch.__version__,"cuda_build":torch.version.cuda,"toolkit_detected":CUDA_HOME,"nvcc":shutil.which("nvcc"),"cl":shutil.which("cl"),"ninja":shutil.which("ninja")}),flush=True)
    assert torch.cuda.is_available(), 'CUDA unavailable'
    d='cuda'; m=torch.tensor([[0.,0.,3.],[.1,.03,3.2]],device=d,requires_grad=True)
    q=torch.tensor([[1.,0.,0.,0.],[1.,0.,0.,0.]],device=d,requires_grad=True)
    s=torch.full((2,3),.1,device=d,requires_grad=True)
    o=torch.tensor([.8,.7],device=d,requires_grad=True)
    c=torch.tensor([[1.,.5,.2],[.1,.8,.3]],device=d,requires_grad=True)
    v=torch.eye(4,device=d)[None]; k=torch.tensor([[[100.,0.,32.],[0.,100.,32.],[0.,0.,1.]]],device=d)
    r,a,_=rasterization(m,q,s,o,c,v,k,64,64)
    assert r.shape==(1,64,64,3) and a.shape==(1,64,64,1)
    assert torch.isfinite(r).all() and torch.isfinite(a).all() and r.max()>0 and a.max()>0
    r.square().mean().backward(); torch.cuda.synchronize()
    for name,t in [('means',m),('quaternions',q),('scales',s),('opacity',o),('colors',c)]:
        assert t.grad is not None and torch.isfinite(t.grad).all(),name+' gradient invalid'
    assert c.grad.abs().sum()>0 and s.grad.abs().sum()>0, 'Missing gradients'
    with torch.no_grad():
        rd,ad,md=rasterization(m,q,s,o,c,v,k,64,64,packed=True,render_mode='RGB+ED')
        torch.cuda.synchronize()
        assert rd.shape==(1,64,64,4) and ad.shape==(1,64,64,1)
        assert torch.isfinite(rd).all() and torch.isfinite(ad).all()
        valid=ad[...,0]>.1
        assert valid.any() and (rd[...,3][valid]>0).all(), 'Invalid expected camera depth'
    from contribution_weights import attribute
    def linear_rgb(colors):
        rgb,alpha,_=rasterization(m.detach(),q.detach(),s.detach(),o.detach(),colors,v,k,64,64,packed=True)
        return rgb[0],alpha[0,...,0]
    scores=attribute(linear_rgb,c.detach(),torch.zeros((64,64,3),device=d),torch.ones((64,64),device=d,dtype=torch.bool),torch)
    assert (scores['visible_mass']>0).all(), 'Missing visible contribution'
    from raster_migration import compare_dense, save_dense
    dense_arrays=dict(rgb=r.detach().cpu().numpy(),alpha=a.detach().cpu().numpy(),
                      rgb_ed=rd.detach().cpu().numpy(),alpha_ed=ad.detach().cpu().numpy(),
                      **{f'grad_{name}':t.grad.detach().cpu().numpy() for name,t in
                         [('means',m),('quats',q),('scales',s),('opacities',o),('colors',c)]})
    if reference_output is not None:
        save_dense(reference_output,dense_arrays)
    parity=compare_dense(compare_reference,dense_arrays) if compare_reference is not None else {'status':'not requested'}
    sparse_report={'status':'not requested'}
    if require_sparse:
        sparse_report=sparse_probe(rasterization,m.detach(),q.detach(),s.detach(),o.detach(),c.detach(),v,k)
    print(json.dumps({'status':'passed' ,'torch':torch.__version__,'cuda':torch.version.cuda,'gsplat':getattr(gsplat,'__version__','unknown'),'gpu':torch.cuda.get_device_name(),'CUDA_HOME':os.environ.get('CUDA_HOME'),'shape':list(r.shape),'gradients':'finite','rgb_ed':'finite','contribution_mass':'verified','capabilities':rasterization.capabilities(),'sparse_probe':sparse_report,'dense_cross_version':parity}),flush=True)

def sparse_probe(backend,m,q,s,o,c,v,k):
    import torch
    # Non-contiguous, unsorted pixels including empty, edge and overlap regions.
    pixels=torch.tensor([[32,34],[0,0],[63,63],[31,31],[17,18],[36,37],[16,16],[32,32]],device=m.device,dtype=torch.int32)
    dense_colors=c.clone().requires_grad_(True)
    r,a,meta=backend(m,q,s,o,dense_colors,v,k,64,64,packed=True,tile_size=16,rasterize_mode='classic')
    y,x=pixels.long().unbind(1); reference=r[0,y,x]; reference_alpha=a[0,y,x]
    local=backend.prepare_sparse_colors(meta,pixels,len(c)); trial_colors=c.clone().requires_grad_(True)
    rgb,alpha=local(trial_colors)
    torch.testing.assert_close(rgb,reference,atol=2e-5,rtol=2e-4)
    torch.testing.assert_close(alpha,reference_alpha,atol=2e-5,rtol=2e-4)
    weights=torch.arange(1,len(pixels)+1,device=c.device,dtype=c.dtype)[:,None]/len(pixels)
    dg,=torch.autograd.grad((reference*weights).sum(),dense_colors)
    sg,=torch.autograd.grad((rgb*weights).sum(),trial_colors)
    torch.testing.assert_close(sg,dg,atol=2e-5,rtol=2e-4)
    torch.cuda.synchronize()
    return {'status':'passed','pixels':len(pixels),'rgb_max_error':float((rgb-reference).abs().max()),'alpha_max_error':float((alpha-reference_alpha).abs().max()),'gradient_max_error':float((sg-dg).abs().max())}


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--require-sparse',action='store_true');p.add_argument('--reference-output');p.add_argument('--compare-reference');a=p.parse_args()
    print('Python:',sys.executable,flush=True); probe(a.require_sparse,a.reference_output,a.compare_reference)

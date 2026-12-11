import numpy as np
import pytest
import torch
from scipy.optimize import lsq_linear
from direct_color import solve
from contextual_density import fit_rows
from test_contextual_density import scene_render
from test_topology_moments import state


def test_coupled_bounded_solution_against_scipy():
    s=state(3);s['means'][:,0]=[-.02,.025,.085];s['scales'][:]=[.06,.07,.004];s['opacities'][:]=[.7,.6,.5]
    render,c,o=scene_render(s);target,_=render(torch.tensor([[1.3,-.15,.4],[.05,.95,.1],[.3,.1,.8]]),o)
    fg=torch.ones(target.shape[:2],dtype=torch.bool);reg=.0001
    r=solve(render,c,o,target,fg,~fg,64,color_regularization=reg,tolerance=2e-6)
    # Independent explicit matrix for this small test only.
    cols=[]
    for i in range(len(c)):
        basis=torch.zeros_like(c);basis[i]=1;rgb,_=render(basis,o);cols.append(rgb[...,0].flatten().numpy())
    A=np.stack(cols,1)/np.sqrt(fg.sum().item());B=target.reshape(-1,3).numpy()/np.sqrt(fg.sum().item())
    A=np.vstack([A,np.eye(len(c))*np.sqrt(reg/len(c))]);B=np.vstack([B,c.numpy()*np.sqrt(reg/len(c))])
    exact=np.stack([lsq_linear(A,B[:,j],bounds=(0,1),tol=1e-12).x for j in range(3)],axis=1)
    np.testing.assert_allclose(r['color'].numpy(),exact,atol=.002)
    assert r['regularized_objective_after']<r['regularized_objective_before']
    assert r['projected_residual']<2e-4
    assert torch.equal(r['before_alpha'],r['after_alpha'])
    assert all(x['regularized_objective']>=y['regularized_objective'] for x,y in zip(r['history'],r['history'][1:]))
    assert (r['color']>=0).all() and (r['color']<=1).all()


def test_hidden_rows_remain_unchanged():
    s=state(2);s['means'][:,0]=[0,5];s['scales'][:]=[.1,.1,.004];render,c,o=scene_render(s)
    target,_=render(torch.tensor([[.9,.1,.7],[.1,.9,.1]]),o);mask=torch.ones(target.shape[:2],dtype=torch.bool)
    r=solve(render,c,o,target,mask,~mask,12,color_regularization=0)
    assert r['unobservable_channels']==3 and torch.equal(r['color'][1],c[1])
    assert r['converged'] and r['best']['foreground_mse']<1e-10


def test_nonfixed_alpha_rejected():
    s=state(1);s['scales'][:]=[.13,.13,.004];render,c,o=scene_render(s);target,a=render(torch.full_like(c,.8),o);fg=torch.ones_like(a,dtype=torch.bool)
    def invalid(col,opa):
        rgb,alpha=render(col,opa);return rgb,alpha*col.mean()
    with pytest.raises(RuntimeError,match='non-fixed'):solve(invalid,c,o,target,fg,~fg,12)


def test_selected_rows_and_reg_same_as_adam():
    s=state(3);s['means'][:,0]=[-.08,0,.08];s['scales'][:]=[.06,.06,.004];render,c,o=scene_render(s)
    desired=c.clone();desired[0]=torch.tensor([.8,.1,.4]);desired[2]=torch.tensor([.1,.8,.2]);target,_=render(desired,o);fg=torch.ones(target.shape[:2],dtype=torch.bool)
    ca,ra=fit_rows(s,[0,2],render,target,fg,~fg,32,'cpu',solver='adam')
    cd,rd=fit_rows(s,[0,2],render,target,fg,~fg,32,'cpu',solver='direct')
    assert ra['color_regularization']==rd['color_regularization']
    def obj(col):
        rgb,_=render(c.index_copy(0,torch.tensor([0,2]),torch.tensor(col)),o)
        return float((rgb-target).square().mean()+ra['color_regularization']*(torch.tensor(col)-c[[0,2]]).square().mean())
    assert obj(cd)<=obj(ca)+1e-8
    assert np.all(s['colors']==.4)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_reference_parity():
    s=state(2);s['means'][:,0]=[-.035,.035];s['scales'][:]=[.08,.08,.004]
    from reference_raster import ReferenceRaster
    def run(device):
        p,q,sc,o,c=[torch.tensor(s[k],device=device) for k in ('means','quats','scales','opacities','colors')]
        K=torch.tensor([[[180.,0,24],[0,180.,24],[0,0,1.]]],device=device);v=torch.eye(4,device=device)[None]
        def render(col,opa):
            rgb,a,_=ReferenceRaster()(p,q,sc,opa,col,v,K,48,48);return rgb[0],a[0,...,0]
        target,a=render(torch.tensor([[.1,.9,.3],[.8,.1,.7]],device=device),o);fg=torch.ones_like(a,dtype=torch.bool)
        return solve(render,c,o,target,fg,~fg,32,color_regularization=.0001)['color'].cpu()
    torch.testing.assert_close(run('cpu'),run('cuda'),atol=2e-4,rtol=2e-4)


def test_unchanged_target_keeps_original():
    s=state(1);s['scales'][:]=[.13,.13,.004];render,c,o=scene_render(s);target,a=render(c,o);fg=torch.ones_like(a,dtype=torch.bool)
    r=solve(render,c,o,target,fg,~fg,12)
    assert r['converged'] and r['best_step']==0 and torch.equal(r['color'],c)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_native_gsplat_selected_fit():
    pytest.importorskip('gsplat')
    from raster_backend import RasterBackend
    backend=RasterBackend();s=state(2);s['means'][:,0]=[-.035,.035];s['scales'][:]=[.08,.08,.004]
    p,q,sc,o,c=[torch.tensor(s[k],device='cuda') for k in ('means','quats','scales','opacities','colors')]
    K=torch.tensor([[[180.,0,24],[0,180.,24],[0,0,1.]]],device='cuda');v=torch.eye(4,device='cuda')[None]
    def render(col,opa):
        rgb,a,_=backend(p,q,sc,opa,col,v,K,48,48,near_plane=.01,packed=True,rasterize_mode='classic');return rgb[0],a[0,...,0]
    target,a=render(torch.tensor([[.1,.9,.3],[.8,.1,.7]],device='cuda'),o);fg=torch.ones_like(a,dtype=torch.bool)
    colors,report=fit_rows(s,[0,1],render,target,fg,~fg,32,'cuda',solver='direct')
    assert report['best']['foreground_mse']<.1*report['baseline']['foreground_mse']
    _,after_alpha=render(torch.tensor(colors,device='cuda'),o);torch.testing.assert_close(after_alpha,a)

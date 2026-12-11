import numpy as np
import pytest
import torch
from scipy.optimize import lsq_linear
from cached_color import box_quadratic
from contextual_density import fit_rows
from test_contextual_density import scene_render
from test_topology_moments import state


@pytest.mark.parametrize('n',[1,2,3,4])
def test_box_against_scipy(n):
    rng=np.random.default_rng(42+n);A=rng.uniform(0,1,(27,n));c=rng.uniform(0,1,(n,3));y=A@rng.uniform(-1,2,(n,3));ridge=.03
    H=A.T@A+ridge*np.eye(n);b=A.T@y+ridge*c
    x=box_quadratic(H,b,c,np.ones(n,bool))
    AA=np.vstack([A,np.eye(n)*ridge**.5]);yy=np.vstack([y,c*ridge**.5]);exact=np.stack([lsq_linear(AA,yy[:,j],bounds=(0,1),tol=1e-13).x for j in range(3)],axis=1)
    np.testing.assert_allclose(x,exact,atol=2e-6)


def scene():
    s=state(5);s['means'][:]=[[-.06,0,2],[0,0,2.1],[.06,0,2.2],[.02,.04,2.3],[5,0,2]];s['scales'][:]=[.08,.07,.004];s['opacities'][:]=.6
    r,c,o=scene_render(s,64);want=c.clone();want[[0,2,3,4]]=torch.tensor([[.8,.2,.1],[.1,.8,.2],[.2,.1,.9],[.9,.9,.9]]);target,a=r(want,o);fg=torch.ones_like(a,dtype=torch.bool);fg[:4]=False
    return s,r,c,o,target,fg


@pytest.mark.parametrize('sparse',[False,True])
def test_cached_real_composition_sparse_and_dense(sparse):
    s,r,c,o,target,fg=scene();calls=[0,0]
    def dense(col,opa):calls[0]+=1;return r(col,opa)
    def factory(pixels):
        def local(col):
            calls[1]+=1;rgb,a=r(col,o);y,x=pixels.T;return rgb[y,x],a[y,x,None]
        return local
    result,report=fit_rows(s,[0,2,3,4],dense,target,fg,~fg,32,'cpu',solver='cached',prepare_sparse=factory if sparse else None)
    assert report['cache_mode']==('sparse' if sparse else 'dense') and report['dense_parity'] and report['cache_fallback'] is None
    assert calls==([4,2] if sparse else [6,0])
    assert report['unobservable_channels']==3 and np.array_equal(result[-1],s['colors'][4])
    assert report['regularized_objective_after']<report['regularized_objective_before']
    # Compare against a separately constructed explicit system with occluders.
    rows=[0,2,3,4];z=c.clone();z[rows]=0;black,_=r(z,o);cols=[]
    for i in rows:
        q=z.clone();q[i]=1;rgb,_=r(q,o);cols.append((rgb-black)[fg][:,0].numpy())
    A=np.stack(cols,1)/np.sqrt(int(fg.sum()));y=(target-black)[fg].numpy()/np.sqrt(int(fg.sum()));reg=report['color_regularization']/4
    AA=np.vstack([A,np.eye(4)*reg**.5]);yy=np.vstack([y,c[rows].numpy()*reg**.5]);exact=np.stack([lsq_linear(AA,yy[:,j],bounds=(0,1),tol=1e-12).x for j in range(3)],axis=1)
    np.testing.assert_allclose(result,exact,atol=1e-5)


def test_sparse_corruption_falls_back_to_direct():
    s,r,c,o,target,fg=scene()
    def factory(pixels):
        def local(col):
            rgb,a=r(col,o);y,x=pixels.T;return rgb[y,x]*.8,a[y,x,None]
        return local
    colors,report=fit_rows(s,[0,2],r,target,fg,~fg,32,'cpu',solver='cached',prepare_sparse=factory)
    expected,_=fit_rows(s,[0,2],r,target,fg,~fg,32,'cpu',solver='direct')
    assert report['cache_fallback'] and 'cache_mode' not in report
    np.testing.assert_array_equal(colors,expected)


def test_large_group_fallback():
    s,r,c,o,target,fg=scene();_,report=fit_rows(s,np.arange(5),r,target,fg,~fg,4,'cpu',solver='cached');assert '1..4' in report['cache_fallback']


def test_unchanged_target_keeps_colors():
    s,r,c,o,target,fg=scene();target,_=r(c,o);color,report=fit_rows(s,[0,2,3,4],r,target,fg,~fg,4,'cpu',solver='cached')
    assert report['best_step']==0 and np.array_equal(color,s['colors'][[0,2,3,4]])


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_native_sparse_cached():
    pytest.importorskip('gsplat')
    from raster_backend import RasterBackend
    b=RasterBackend()
    if not b.capabilities()['sparse_color_api_available']:pytest.skip('gsplat sparse API unavailable')
    s=state(3);s['means'][:,0]=[-.03,0,.03];s['scales'][:]=[.08,.07,.004];s['opacities'][:]=.6
    p,q,sc,o,c=[torch.tensor(s[k],device='cuda') for k in ('means','quats','scales','opacities','colors')];K=torch.tensor([[[180.,0,32],[0,180.,32],[0,0,1.]]],device='cuda');v=torch.eye(4,device='cuda')[None];latest={}
    def render(col,opa):
        rgb,a,m=b(p,q,sc,opa,col,v,K,64,64,near_plane=.01,packed=True,rasterize_mode='classic');latest['meta']=m;return rgb[0],a[0,...,0]
    def factory(pixels):return b.prepare_sparse_colors(latest.pop('meta'),pixels,len(c))
    target,a=render(torch.tensor([[.8,.2,.1],[.4,.4,.4],[.2,.8,.3]],device='cuda'),o);fg=torch.ones_like(a,dtype=torch.bool)
    color,r=fit_rows(s,[0,2],render,target,fg,~fg,32,'cuda',solver='cached',prepare_sparse=factory)
    assert r['cache_mode']=='sparse' and r['dense_parity'] and r['cache_fallback'] is None
    dense,_=fit_rows(s,[0,2],render,target,fg,~fg,32,'cuda',solver='cached')
    np.testing.assert_allclose(color,dense,atol=1e-4)

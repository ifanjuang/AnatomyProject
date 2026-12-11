import numpy as np
import torch
import pytest
from local_geometry import propose_geometry
from test_topology_moments import state
from topology_moments import covariances
from reference_raster import ReferenceRaster
from loss_aware_topology import optimize_local
from transaction_session import RasterEvaluator
from contextual_density import fit_rows
from gaussian_store import GaussianStore


def scene():
    s=state(1);s['means'][0]=[0,0,2];s['scales'][0]=[.12,.08,.004];s['opacities'][0]=.6;s['colors'][0]=[.7,.3,.2]
    K=torch.tensor([[[180.,0,32.],[0,180.,32.],[0,0,1.]]]);view=torch.eye(4)[None]
    def rgb(p,q,sc,o,c):return ReferenceRaster()(p,q,sc,o,c,view,K,64,64)[0][0]
    def raster(st,*_):
        r,a,_=ReferenceRaster()(*[torch.tensor(st[k]) for k in ('means','quats','scales','opacities','colors')],view,K,64,64,render_mode='RGB+ED')
        return r[0,...,:3].numpy(),a[0,...,0].numpy(),r[0,...,3].numpy()
    t={k:v.copy() for k,v in s.items()};t['means'][0,0]=.025
    target=torch.tensor(raster(t)[0]);mask=torch.ones((64,64),dtype=torch.bool)
    return s,rgb,raster,target,mask


def test_geometry_bounds_and_improvement():
    s,rgb,raster,target,mask=scene();n=np.array([[0,0,1.]])
    variants=list(propose_geometry(s,[0],n,rgb,target,mask));assert variants
    before=((raster(s)[0]-target.numpy())**2).mean();best=before
    for name,a in variants:
        d=a['means']-s['means'];assert abs(float(d[0]@n[0]))<1e-7
        assert float(d[0]@np.linalg.solve(covariances(s['scales'],s['quats'])[0],d[0]))<=.25**2+1e-6
        assert a['scales'][0,2]==s['scales'][0,2]
        assert np.max(np.abs(np.log(a['scales']/s['scales'])))<=.120001
        assert float((torch.logit(torch.tensor(a['opacities']))-torch.logit(torch.tensor(s['opacities']))).abs().max())<=.150001
        t=dict(s,**a);best=min(best,((raster(t)[0]-target.numpy())**2).mean())
    assert best<before*.15
    print('geometry_mse',float(before),float(best))


@pytest.mark.parametrize('dense_prior',[False,True])
@pytest.mark.parametrize('solver',['gradient','lm'])
def test_transaction_chooses_geometry(tmp_path,dense_prior,solver):
    s,rgb,raster,target,mask=scene()
    # Only observed central surface has known depth. A dense prior deliberately
    # exercises the coverage guard, which must not be weakened for RGB gains.
    depth=np.full((64,64),2.) if dense_prior else np.where(raster(s)[1]>.15,2.,np.nan)
    e=RasterEvaluator(raster,{}, {},target.numpy(),mask.numpy(),depth)
    def fit(st,rows):
        p,q,sc,o,c=[torch.tensor(st[k]) for k in ('means','quats','scales','opacities','colors')]
        def rr(colors,opacities):
            r=rgb(p,q,sc,opacities,colors);a=torch.tensor(raster(st)[1]);return r,a
        return fit_rows(st,rows,rr,target,mask,~mask,32,'cpu',solver='cached')
    def refine(st,rows):
        for name,a in propose_geometry(st,rows,np.array([[0,0,1.]]),rgb,target,mask,solver=solver):
            trial=GaussianStore(st).candidate(ids=st['ids'][rows],attributes=a).snapshot();c,info=fit(trial,rows);yield name,dict(a,colors=c),info
    final,r=optimize_local(s,s['ids'],lambda *_:(),fit,e,tmp_path/'tx',budget=0,refine=refine)
    print([(a['profile'],a['preview']['reasons'],a['utility']) for a in r['decisions'][0]['alternatives']])
    if dense_prior:
        assert r['status']=='rollback' and any('depth_valid_fraction' in reason for a in r['decisions'][0]['alternatives'] for reason in a['preview']['reasons'])
        np.testing.assert_array_equal(final['means'],s['means']);return
    assert 'geometry' in r['decisions'][0]['selected']
    assert len(final['ids'])==1 and final['means'][0,2]==2
    assert e(final)['mse']<e(s)['mse']*.2
    print('transaction_mse',e(s)['mse'],e(final)['mse'],r['decisions'][0]['selected'])


def test_no_gradient_and_bad_normal():
    s,rgb,raster,target,mask=scene()
    assert not list(propose_geometry(s,[0],np.array([[0,0,1.]]),lambda *a:target,target,mask))
    with pytest.raises(ValueError):list(propose_geometry(s,[0],np.array([[0,0,0.]]),rgb,target,mask))


def test_rotated_surface_and_unselected_rows():
    s,rgb,_,target,mask=scene()
    from scipy.spatial.transform import Rotation
    q=Rotation.from_euler('y',20,degrees=True).as_quat()[[3,0,1,2]]
    n=Rotation.from_euler('y',20,degrees=True).apply([0,0,1.])
    s['quats'][0]=q
    s={k:np.repeat(v,2,axis=0) for k,v in s.items()};s['ids'][1]=1;s['means'][1]=[.2,0,2.1]
    orig={k:v.copy() for k,v in s.items()}
    def checked(p,q,sc,o,c):
        for k,x in zip(('means','quats','scales','opacities','colors'),(p,q,sc,o,c)):
            np.testing.assert_array_equal(x[1].detach().numpy(),orig[k][1])
        return rgb(p,q,sc,o,c)
    variants=list(propose_geometry(s,[0],n[None],checked,target,mask));assert variants
    for _,a in variants:
        d=a['means'][0]-s['means'][0];assert abs(d@n)<2e-7
        assert a['scales'][0,2]==s['scales'][0,2]
    for k in s:np.testing.assert_array_equal(s[k],orig[k])


def test_lm_candidates_and_memory_fallback():
    s,rgb,raster,target,mask=scene();n=np.array([[0,0,1.]])
    before={k:v.copy() for k,v in s.items()};d={};calls=[]
    def counted(*a):calls.append(1);return rgb(*a)
    proposals=list(propose_geometry(s,[0],n,counted,target,mask,solver='lm',diagnostics=d))
    assert d['lm_status']=='accepted' and proposals[0][0]=='lm'
    assert len(calls)==1+d['lm_probe_calls']+d['lm_trial_calls']
    assert d['lm_probe_calls']<=6 and d['lm_trial_calls']<=2
    assert d['lm_gain_ratio']>=.1 and d['lm_loss_after']<d['lm_loss_before']
    for name,a in proposals:
        assert abs(float((a['means'][0]-s['means'][0])@n[0]))<1e-7
        assert a['scales'][0,2]==s['scales'][0,2]
    for k in s:np.testing.assert_array_equal(s[k],before[k])
    d={};calls.clear()
    fallback=list(propose_geometry(s,[0],n,counted,target,mask,solver='lm',diagnostics=d,max_lm_bytes=1))
    assert d['lm_status']=='memory_budget' and len(calls)==1
    assert [k for k,_ in fallback]==[k for k,_ in proposals if k!='lm']


def test_saturated_opacity_no_geometry_proposal():
    s,rgb,raster,target,mask=scene();s['opacities'][0]=1.;d={}
    assert not list(propose_geometry(s,[0],np.array([[0,0,1.]]),rgb,target,mask,solver='lm',diagnostics=d))
    assert d['lm_status']=='saturated_opacity'

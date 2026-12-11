import json
import numpy as np
import pytest
import torch
from PIL import Image
from topology_moments import multi_split
from test_topology_moments import state,moments
from test_contextual_density import scene_render
from transaction_session import RasterEvaluator,TransactionSession
from transaction_core import Rule
from gaussian_store import GaussianStore
from loss_aware_topology import optimize_local
from contextual_density import fit_rows
from refine_topology import run,write_ply
from reference_raster import ReferenceRaster
from pipeline import Cache


@pytest.mark.parametrize('count',[2,3,4])
@pytest.mark.parametrize('angle',[0.,.4])
def test_multi_moments(count,angle):
    s=state(1);n=np.array([np.sin(angle),0,np.cos(angle)])
    p=multi_split(s,0,n,count=count,fraction=.65,start_id=1)
    a=p['add'];GaussianStore(s).candidate(remove=p['remove'],add=a)
    for x,y in zip(moments(s),moments(a)):np.testing.assert_allclose(x,y,rtol=3e-5,atol=1e-8)
    np.testing.assert_allclose((a['means']-s['means'])@n,0,atol=2e-7)
    assert len(a['ids'])==count and len(p['parents'])==count


def make_scene(count=4):
    s=state(2);s['means'][:,0]=[-.24,.24];s['scales'][:]=[.08,.06,.004];s['opacities'][:]=.45
    p=multi_split(s,1,np.array([0,0,1.]),count=count,start_id=2)
    p['add']['colors'][:]=np.array([[.9,.05,.1],[.05,.9,.1],[.1,.05,.9],[.85,.85,.05]])[:count]
    t=GaussianStore(s).candidate(remove=p['remove'],add=p['add']).snapshot();t['colors'][0]=[.75,.2,.1]
    rr,c,o=scene_render(t,96);target,a=rr(c,o);mask=torch.ones_like(a,dtype=torch.bool);depth=np.full((96,96),2.)
    # Evaluate RGB, alpha and expected axial depth with the same numerical raster.
    def evaluate(st,*_):
        p,q,sc,o,c=[torch.tensor(st[k]) for k in ('means','quats','scales','opacities','colors')]
        K=torch.tensor([[[180.,0,48.],[0,180.,48.],[0,0,1.]]]);view=torch.eye(4)[None]
        r,a,_=ReferenceRaster()(p,q,sc,o,c,view,K,96,96,render_mode='RGB+ED')
        return r[0,...,:3].numpy(),a[0,...,0].numpy(),r[0,...,3].numpy()
    ev=RasterEvaluator(evaluate,{}, {},target.numpy(),mask.numpy(),depth)
    def fit(st,rows):
        rr,_,_=scene_render(st,96);return fit_rows(st,rows,rr,target,mask,~mask,64,'cpu',solver='direct')
    def propose(st,row,next_id,remaining):
        for k in (2,3,4):
            if k-1<=remaining:yield f'split-{k}',multi_split(st,row,np.array([0,0,1.]),count=k,start_id=next_id)
    return s,ev,fit,propose


def test_local_mixed_real_raster(tmp_path):
    s,e,f,p=make_scene();final,r=optimize_local(s,s['ids'],p,f,e,tmp_path/'tx',budget=3,child_cost=1e-7)
    print('MIXED',[(d['selected'],[(a['profile'],a['utility'],a['preview']['reasons']) for a in d['alternatives']]) for d in r['decisions']],e(s)['mse'],e(final)['mse'])
    assert [d['selected'] for d in r['decisions']]==['parent-color','split-4']
    assert r['added_count']==3 and len(final['ids'])==5
    assert e(final)['mse']<e(s)['mse']*.05
    assert final['ids'].tolist()==[0,2,3,4,5]
    resumed=TransactionSession.resume(tmp_path/'tx',e)
    for k in final:np.testing.assert_array_equal(resumed.snapshot()[k],final[k])


def test_budget_zero_and_child_cost(tmp_path):
    s,e,f,p=make_scene();final,r=optimize_local(s,s['ids'],p,f,e,tmp_path/'tx',budget=0)
    assert r['added_count']==0 and len(final['ids'])==2
    assert all(len(d['alternatives'])==1 for d in r['decisions'])
    final,r=optimize_local(s,s['ids'],p,f,e,tmp_path/'priced',budget=3,child_cost=1.)
    assert r['added_count']==0 and len(final['ids'])==2
    assert any(len(d['alternatives'])>1 for d in r['decisions'])


def test_preview_no_mutation_and_lineage(tmp_path):
    s,e,_,_=make_scene();session=TransactionSession(s,e,{'mse':Rule('min',0.,0.)},checkpoint_dir=tmp_path/'tx')
    p=multi_split(s,1,np.array([0,0,1.]),count=4,start_id=2)
    original=(tmp_path/'tx/head.json').read_bytes();result=session.preview_patch(p,objective='mse',min_gain=1e-10)
    assert result['revision']==0 and (tmp_path/'tx/head.json').read_bytes()==original
    for k in s:np.testing.assert_array_equal(s[k],session.snapshot()[k])
    with pytest.raises(ValueError):session.preview_patch(dict(p,parents={}),objective='mse',min_gain=1e-10)


class ReferenceSparseAdapter(ReferenceRaster):
    """Exercise the worker's sparse interface; this reference computes dense then gathers."""
    def capabilities(self):return {'sparse_color_api_available':True}
    def __call__(self,p,q,s,o,c,view,K,w,h,**opts):
        rgb,alpha,meta=super().__call__(p,q,s,o,c,view,K,w,h,**opts)
        return rgb,alpha,dict(geometry=(p,q,s,o,view,K,w,h),options=opts)
    def prepare_sparse_colors(self,meta,pixels,n):
        p,q,s,o,view,K,w,h=meta['geometry'];y,x=pixels.T
        assert len(p)==n
        def render(col):
            rgb,a,_=ReferenceRaster()(p,q,s,o,col,view,K,w,h,**meta['options'])
            return rgb[0,y,x],a[0,y,x]
        return render


@pytest.mark.parametrize("solver,backend,geometry_refine",[("direct",ReferenceRaster,False),("cached",ReferenceRaster,False),("cached",ReferenceSparseAdapter,False),("cached",ReferenceRaster,True)])
def test_worker_multi_real_raster(tmp_path,solver,backend,geometry_refine):
    job=tmp_path/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state(1);s['scales'][0]=[.10,.07,.004];s['opacities'][0]=.45
    p=job/'PLY/000000.ply';write_ply(p,s);original=p.read_bytes()
    patch=multi_split(s,0,np.array([0,0,1.]),count=4,start_id=1);children=patch['add'];children['colors'][:]=[[.9,.05,.1],[.05,.9,.1],[.1,.05,.9],[.85,.85,.05]]
    render,c,o=scene_render(children,96);target,_=render(c,o)
    Image.fromarray((target.numpy()*255).round().astype(np.uint8)).save(job/'cache/000000.png')
    np.savez(job/'cache/000000.npz',depth=np.full((96,96),2,np.float32));Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=96,height=96,focal_px=180)])))
    r=run(job,device='cpu',backend=backend(),contextual=True,loss_aware=True,max_new=3,fit_steps=64,max_edits=1,child_normals='shared',color_solver=solver,geometry_refine=geometry_refine)
    print('WORKER',r['transaction']['decisions'][0]['selected'],[(a['profile'],a['utility'],a['preview']['reasons']) for a in r['transaction']['decisions'][0]['alternatives']])
    assert r['status']=='accepted' and r['final_count']==4 and p.read_bytes()==original
    if geometry_refine:
        assert r['geometry_refine'] and '-geometry-' in r['transaction']['decisions'][0]['selected']
        assert any('-geometry-' in a['profile'] for d in r['transaction']['decisions'] for a in d['alternatives'])
    if backend is ReferenceSparseAdapter:
        assert all(a['fit']['cache_mode']=='sparse' and a['fit']['dense_parity'] for d in r['transaction']['decisions'] for a in d['alternatives'])


def test_three_child_detail_and_partial_budget(tmp_path):
    s,e,f,p=make_scene(3);final,r=optimize_local(s,s['ids'],p,f,e,tmp_path/'tx',budget=2,child_cost=1e-7)
    assert [d['selected'] for d in r['decisions']]==['parent-color','split-3']
    assert r['added_count']==2 and len(final['ids'])==4
    assert e(final)['mse']<e(s)['mse']*.05
    assert not any(a['profile']=='split-4' for d in r['decisions'] for a in d['alternatives'])


def test_local_cumulative_gate_and_unique_ids(tmp_path):
    s=state(2)
    def evaluate(st,*_):
        n=len(st['ids']);v=.1-.02*(n-2);alpha=.9-.0015*(n-2)
        return np.full((2,2,3),v),np.full((2,2),alpha),np.full((2,2),2.)
    ev=RasterEvaluator(evaluate,{}, {},np.zeros((2,2,3)),np.ones((2,2),bool),np.full((2,2),2.))
    def fit(st,rows):return st['colors'][rows].copy(),{}
    def propose(st,row,next_id,remaining):yield 'split-2',multi_split(st,row,np.array([0,0,1.]),count=2,start_id=next_id)
    final,r=optimize_local(s,s['ids'],propose,fit,ev,tmp_path/'gate',budget=2)
    assert [d['selected'] for d in r['decisions']]==['split-2','keep']
    assert any('cumulative' in reason for a in r['decisions'][1]['alternatives'] for reason in a['preview']['reasons'])
    assert len(final['ids'])==3
    # With a constant alpha, both commits are valid and allocate fresh IDs.
    ev2=RasterEvaluator(lambda st,*_: (np.full((2,2,3),.1-.02*(len(st['ids'])-2)),np.full((2,2),.9),np.full((2,2),2.)),{}, {},np.zeros((2,2,3)),np.ones((2,2),bool),np.full((2,2),2.))
    final,r=optimize_local(s,s['ids'],propose,fit,ev2,tmp_path/'ids',budget=2)
    assert r['commits']==2 and final['ids'].tolist()==[2,3,4,5]

import json
import pytest
import numpy as np
import torch
from PIL import Image
from contextual_density import rank,fit_rows
from reference_raster import ReferenceRaster
from test_topology_moments import state
from contribution_weights import attribute
from gpu_neighborhood import neighborhood_evidence
from refine_topology import run,write_ply
from pipeline import Cache


def scene_render(s,w=48):
    p,q,sc,o,c=[torch.tensor(s[k]) for k in ('means','quats','scales','opacities','colors')]
    K=torch.tensor([[[180.,0,w/2],[0,180.,w/2],[0,0,1.]]]);view=torch.eye(4)[None]
    def render(colors,opacity):
        rgb,a,_=ReferenceRaster()(p,q,sc,opacity,colors,view,K,w,w)
        return rgb[0],a[0,...,0]
    return render,c,o


def test_real_alpha_and_attribution():
    s=state(2);s['means'][:]=[[0,0,2],[0,0,2.1]];s['opacities'][:]=[.4,.5];s['colors'][:]=[[1,0,0],[0,1,0]]
    render,c,o=scene_render(s,49);rgb,a=render(c,o)
    torch.testing.assert_close(rgb[24,24],torch.tensor([.4,.3,0.]));torch.testing.assert_close(a[24,24],torch.tensor(.7))
    scores=attribute(lambda col:render(col,o),c,torch.zeros_like(rgb),torch.ones_like(a,dtype=torch.bool),torch)
    np.testing.assert_allclose(scores['visible_mass'].sum(),a.sum(),rtol=1e-6)


def test_weighted_tangent_neighborhood():
    s=state(3);s['means'][:]=[[0,0,2],[.003,0,2],[0,0,2.012]]
    t=lambda k:torch.tensor(s[k]);n=torch.tensor([[0.,0,1.]]*3)
    e=neighborhood_evidence(t('means'),t('scales'),t('quats'),torch.tensor([0]),normal_sources={'depth':n},weights=torch.tensor([1.,.5,1.]))
    assert e['neighborhood_complete'][0] and e['neighborhood_depth_tangent_compatible_count'][0]==1
    assert .49<e['neighborhood_depth_tangent_weight'][0]<=.5
    assert torch.isnan(e['neighborhood_depth_tangent_weight'][1:]).all()


def test_rank_mean_residual_not_only_mass():
    s=state(3);s['means'][:,0]=[0,1,2]
    scores=dict(visible_mass=np.array([100.,10.,1.],np.float32),weighted_residual=np.array([2.,1.,.8],np.float32),mean_residual=np.array([.02,.1,.8],np.float32))
    chosen,r=rank(s,np.ones(3,bool),np.tile(np.array([0,0,1.],np.float32),(3,1)),scores,1,'cpu')
    assert chosen.tolist()==[2] and r['complete']==3


def test_selected_fit_real_raster():
    s=state(2);s['means'][:,0]=[-.08,.08];render,c,o=scene_render(s)
    target,_=render(torch.tensor([[.8,.2,.1],[.4,.4,.4]]),o);mask=torch.ones(target.shape[:2],dtype=torch.bool)
    colors,r=fit_rows(s,[0],render,target,mask,~mask,32,'cpu')
    assert r['best']['foreground_mse']<.1*r['baseline']['foreground_mse']
    assert colors.shape==(1,3) and np.all(s['colors']==.4)


@pytest.mark.parametrize("solver",["adam","direct","cached"])
def test_worker_real_reference_raster_parent_first(tmp_path,solver):
    job=tmp_path/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state(1);s['scales'][0]=[.13,.13,.004];s['opacities'][0]=.8
    p=job/'PLY/000000.ply';write_ply(p,s);original=p.read_bytes()
    render,c,o=scene_render(s);target,_=render(torch.tensor([[.8,.2,.1]]),o)
    Image.fromarray((target.numpy()*255).round().astype(np.uint8)).save(job/'cache/000000.png')
    np.savez(job/'cache/000000.npz',depth=np.full((48,48),2,np.float32));Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=48,height=48,focal_px=180)])))
    r=run(job,device='cpu',backend=ReferenceRaster(),contextual=True,fit_steps=32,max_edits=1,color_solver=solver)
    assert r['status']=='accepted' and r['final_count']==1 and r['transaction']['selected_proposal']==0
    assert r['proposal_profiles'][0]=='parent-color' and p.read_bytes()==original
    print('REAL MSE',r['local_color_fits'][0]['baseline']['foreground_mse'],r['local_color_fits'][0]['best']['foreground_mse'])


@pytest.mark.parametrize("solver",["adam","direct","cached"])
def test_worker_real_reference_raster_split_colors(tmp_path,solver):
    from topology_moments import split
    job=tmp_path/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state(1);s['scales'][0]=[.10,.07,.004];s['opacities'][0]=.55
    p=job/'PLY/000000.ply';write_ply(p,s);original=p.read_bytes()
    patch=split(s,[0],np.array([[0,0,1.]]),fraction=.5,start_id=1);children=patch['add'];children['colors'][:]=[[.85,.1,.4],[.1,.85,.4]]
    render,c,o=scene_render(children);target,_=render(c,o)
    Image.fromarray((target.numpy()*255).round().astype(np.uint8)).save(job/'cache/000000.png')
    np.savez(job/'cache/000000.npz',depth=np.full((48,48),2,np.float32));Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=48,height=48,focal_px=180)])))
    r=run(job,device='cpu',backend=ReferenceRaster(),contextual=True,fit_steps=64,max_edits=1,child_normals='shared',color_solver=solver)
    print('SPLIT',r['status'],r['final_count'],r['proposal_profiles'],r['local_color_fits'],r['transaction']['proposal_results'])
    assert r['status']=='accepted' and r['final_count']==2 and r['proposal_profiles'][r['transaction']['selected_proposal']]=='child-color'
    assert p.read_bytes()==original


def test_split_must_beat_admissible_parent(tmp_path):
    from topology_moments import split
    from refine_topology import transact
    from transaction_session import RasterEvaluator
    s=state(1);parent=dict(ids=s['ids'],attributes=dict(colors=np.full((1,3),.7,np.float32)))
    patch=split(s,[0],np.array([[0,0,1.]]),start_id=1);patch['add']['colors'][:]=.6
    # actual reference raster, but target is the parent with a different color.
    render,c,o=scene_render(s);target,a=render(torch.full_like(c,.7),o);mask=a.numpy()>.05
    def evaluate(st,*_):
        rr,cc,oo=scene_render(st);rgb,alpha=rr(cc,oo);return rgb.numpy(),alpha.numpy(),np.full((48,48),2.)
    ev=RasterEvaluator(evaluate,{}, {},target.numpy(),mask,np.full((48,48),2.))
    final,r=transact(s,[patch,parent],ev,'split',tmp_path/'tx',budget=1,parent_comparator=parent)
    assert r['parent_preview']['admissible'] and r['selected_proposal']==1 and len(final['ids'])==1
    assert 'insufficient_gain' in r['proposal_results'][0]['reasons']

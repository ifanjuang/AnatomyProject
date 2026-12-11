import numpy as np
import pytest
from topology_moments import split,merge,mass,covariances,compatible_pairs
from gaussian_store import GaussianStore
from refine_topology import transact,write_ply
from transaction_session import RasterEvaluator
from ply_audit import read_vertices,columns
from refine_direct import rgb_from_sh,RGB_FIELDS


def state(n=3):
    return dict(ids=np.arange(n,dtype=np.int64),means=np.array([[i*.003,0,2] for i in range(n)],dtype=np.float32),scales=np.tile(np.array([.04,.02,.004],np.float32),(n,1)),quats=np.tile(np.array([1.,0,0,0],np.float32),(n,1)),opacities=np.full(n,.4,np.float32),colors=np.full((n,3),.4,np.float32))

def moments(s):
    m=mass(s['scales'],s['opacities']);p=s['means'].astype(float);mu=(p*m[:,None]).sum(0)/m.sum();d=p-mu;C=covariances(s['scales'],s['quats']);return m.sum(),mu,((C+d[:,:,None]*d[:,None,:])*m[:,None,None]).sum(0)/m.sum()

@pytest.mark.parametrize('angle',[0,.4,.9])
def test_split_moments_and_tangent(angle):
    s=state(1);n=np.array([[np.sin(angle),0,np.cos(angle)]]);p=split(s,[0],n,start_id=1);a=p['add'];GaussianStore(s).candidate(remove=p['remove'],add=a)
    for x,y in zip(moments(s),moments(a)):np.testing.assert_allclose(x,y,rtol=3e-5,atol=1e-8)
    np.testing.assert_allclose((a['means']-s['means'])@n.T,0,atol=1e-7)
    assert p['parents']=={1:[0],2:[0]}

def test_merge_moments_and_disjoint():
    s=state(2);s['opacities'][1]=.2; s['colors'][1]=.41;p=merge(s,[[0,1]],start_id=2);a=p['add']
    for x,y in zip(moments(s),moments(a)):np.testing.assert_allclose(x,y,rtol=3e-5,atol=1e-8)
    assert p['parents']=={2:[0,1]}
    with pytest.raises(ValueError):merge(s,[[0,1],[1,0]],start_id=2)

def test_pair_protect_layers_and_color():
    s=state();n=np.tile([0,0,1.],(3,1));good=np.ones(3,bool)
    assert len(compatible_pairs(s,good,n))==1
    s['means'][1,2]+=.004;s['colors'][2]=.7
    assert not len(compatible_pairs(s,good,n))
    good[:]=False;assert not len(compatible_pairs(s,good,n))

def test_transaction_and_export(tmp_path):
    s=state();p=split(s,[0],np.array([[0,0,1.]]),start_id=3)
    def evaluate(st,*_):
        a=np.full((2,2),.9);rgb=np.full((2,2,3),.5 if len(st['ids'])==4 else .4);return rgb,a,np.full((2,2),2.)
    e=RasterEvaluator(evaluate,{}, {},np.full((2,2,3),.5),np.ones((2,2),bool),np.full((2,2),2.))
    final,r=transact(s,[p],e,'split',tmp_path/'accepted',budget=1);assert r['status']=='accepted';assert len(final['ids'])==4
    write_ply(tmp_path/'out.ply',final);v,_=read_vertices(tmp_path/'out.ply');np.testing.assert_allclose(columns(v,('x','y','z')),final['means']);np.testing.assert_allclose(rgb_from_sh(columns(v,RGB_FIELDS)),final['colors']);np.testing.assert_allclose(1/(1+np.exp(-v['opacity'])),final['opacities'],rtol=1e-6)
    def bad(st,*_):
        rgb,a,d=evaluate(st);return rgb,(a-.2 if len(st['ids'])==4 else a),d
    e=RasterEvaluator(bad,{}, {},np.full((2,2,3),.5),np.ones((2,2),bool),np.full((2,2),2.))
    final,r=transact(s,[p],e,'split',tmp_path/'rejected',budget=1);assert r['status']=='rollback'
    for k in s:np.testing.assert_array_equal(s[k],final[k])

def test_merge_objective(tmp_path):
    s=state();p=merge(s,[[0,1]],start_id=3)
    e=RasterEvaluator(lambda st,*_: (np.full((2,2,3),.4),np.full((2,2),.9),np.full((2,2),2.)),{}, {},np.full((2,2,3),.4),np.ones((2,2),bool),np.full((2,2),2.))
    final,r=transact(s,[p],e,'merge',tmp_path/'merge',budget=1);assert r['status']=='accepted';assert len(final['ids'])==2

def test_actual_worker(tmp_path):
    import json
    import torch
    from PIL import Image
    from direct_gs import save
    from pipeline import Cache
    from refine_topology import run
    job=tmp_path/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state();p=job/'PLY/000000.ply';save(p,s['means'],np.full((3,3),100,np.uint8),s['scales'],s['quats']);original=p.read_bytes()
    Image.fromarray(np.full((64,64,3),128,np.uint8)).save(job/'cache/000000.png');np.savez(job/'cache/000000.npz',depth=np.full((64,64),2,np.float32));Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=64,height=64,focal_px=80)])))
    class Mock:
        version='synthetic'
        def __call__(self,p,q,s,o,c,view,K,w,h,**opts):
            # Equal fixed alpha mass, candidate appearance improvement on split.
            alpha=.9;rgb=(c.mean(0)*alpha).expand(1,h,w,3)
            if opts.get('render_mode')=='RGB+ED':
                if len(p)==4:rgb=rgb+.1
                rgb=torch.cat((rgb,p[:,2].mean().expand(1,h,w,1)),dim=-1)
            return rgb,torch.full((1,h,w,1),alpha),{}
    result=run(job,backend=Mock(),device='cpu',max_edits=1)
    assert result['status']=='accepted' and result['final_count']==4
    assert p.read_bytes()==original and result['output']
    assert result['transaction']['attempts'][0]['topology']['parents']

def test_local_depth_regression(tmp_path):
    s=state();p=split(s,[0],np.array([[0,0,1.]]),start_id=3)
    def render(st,*_):
        d=np.full((2,2),2.);rgb=np.full((2,2,3),.4)
        if len(st['ids'])==4:d[0,0]=2.01;rgb[:]=.5
        return rgb,np.full((2,2),.9),d
    # One tile worsens while global mean remains below 0.001 if distributed over 16 pixels.
    def bigger(st,*_):
        rgb,a,d=render(st);rr=np.full((4,4,3),rgb[0,0]);dd=np.full((4,4),2.);dd[0,0]=d[0,0];return rr,np.full((4,4),.9),dd
    e=RasterEvaluator(bigger,{}, {},np.full((4,4,3),.5),np.ones((4,4),bool),np.full((4,4),2.),tile_size=1)
    final,r=transact(s,[p],e,'split',tmp_path/'local_depth',budget=1)
    assert r['status']=='rollback'
    assert 'tile_0_0_depth_fixed_log_error:step' in r['attempts'][0]['reasons']


def _minor_errors(s,n):
    _,axes=np.linalg.eigh(covariances(s['scales'],s['quats']))
    return np.rad2deg(np.arccos(np.clip(np.abs(np.sum(axes[:,:,0]*n,axis=1)),0,1)))

@pytest.mark.parametrize('angle',[1,5,10,20])
def test_individual_child_normals_preserve_moments(angle):
    from topology_moments import orient_split_children
    s=state(1);a=split(s,[0],np.array([[0,0,1.]]),fraction=.6,start_id=1)['add']
    r=np.deg2rad(angle);n=np.array([[np.sin(r),0,np.cos(r)],[-np.sin(r),0,np.cos(r)]])
    b,changed=orient_split_children(a,n)
    assert changed.tolist()==[True]
    assert np.all(_minor_errors(b,n)<_minor_errors(a,n))
    assert not np.allclose(covariances(b['scales'],b['quats'])[0],covariances(b['scales'],b['quats'])[1])
    for x,y in zip(moments(s),moments(b)):np.testing.assert_allclose(x,y,rtol=3e-5,atol=1e-8)
    np.testing.assert_array_equal(b['means'],a['means'])
    np.testing.assert_array_equal(b['ids'],a['ids'])
    GaussianStore.validate(b)

@pytest.mark.parametrize('n',[
    [[0.,0.,1.],[0.,0.,1.]], # no differential evidence
    [[float('nan'),0.,1.],[0.,0.,1.]], # missing normal
    [[1.,0.,0.],[-1.,0.,0.]], # implausible orientation
    [[.1,0.,np.sqrt(.99)],[.1,0.,np.sqrt(.99)]], # common rotation incompatible with exact moments
])
def test_individual_child_normals_fallback(n):
    from topology_moments import orient_split_children
    s=state(1);a=split(s,[0],np.array([[0,0,1.]]),start_id=1)['add']
    b,changed=orient_split_children(a,np.array(n));assert not changed.any()
    for k in a:np.testing.assert_array_equal(a[k],b[k])

def test_child_normal_axis_sign_invariance():
    from topology_moments import orient_split_children
    a=split(state(1),[0],np.array([[0,0,1.]]),start_id=1)['add']
    n=np.array([[.1,0,np.sqrt(.99)],[-.1,0,np.sqrt(.99)]])
    b,ch=orient_split_children(a,n);c,ch2=orient_split_children(a,n*np.array([[-1],[1]]))
    assert ch.all() and ch2.all()
    np.testing.assert_allclose(covariances(b['scales'],b['quats']),covariances(c['scales'],c['quats']),atol=1e-10)

@pytest.mark.parametrize('mode,expected,reject_adaptive,placement,reject_placement',[('adaptive',1,False,'fixed',False),('shared',0,False,'fixed',False),('adaptive',1,True,'fixed',False),('adaptive',1,False,'adaptive',False),('adaptive',1,False,'adaptive',True)])
def test_worker_curved_surface_child_normals(tmp_path,mode,expected,reject_adaptive,placement,reject_placement):
    import json
    import torch
    from PIL import Image
    from direct_gs import save
    from pipeline import Cache
    from refine_topology import run
    job=tmp_path/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state();p=job/'PLY/000000.ply';save(p,s['means'],np.full((3,3),100,np.uint8),s['scales'],s['quats']);original=p.read_bytes()
    size=96;f=300.;x=(np.arange(size)-(size-1)/2)/f
    d=np.broadcast_to(2/(1+4*x*x),(size,size)).astype(np.float32)
    Image.fromarray(np.full((size,size,3),128,np.uint8)).save(job/'cache/000000.png');np.savez(job/'cache/000000.npz',depth=d);Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=size,height=size,focal_px=f)])))
    class Mock:
        version='synthetic-curved'
        def __call__(self,p,q,s,o,c,view,K,w,h,**opts):
            rgb=(c.mean(0)*.9).expand(1,h,w,3)
            if opts.get('render_mode')=='RGB+ED':
                if len(p)==4:
                    C=covariances(s[-2:].cpu().numpy(),q[-2:].cpu().numpy())
                    reject=(reject_adaptive and not np.allclose(C[0],C[1])) or (reject_placement and float((p[-1]-p[-2]).norm())<.035)
                    rgb=rgb+(-.1 if reject else .1)
                rgb=torch.cat((rgb,p[:,2].mean().expand(1,h,w,1)),dim=-1)
            return rgb,torch.full((1,h,w,1),.9),{}
    result=run(job,backend=Mock(),device='cpu',max_edits=1,split_fraction=.6,child_normals=mode,split_placement=placement)
    assert result['status']=='accepted' and result['final_count']==4
    assert result['child_normal_oriented_proposals']==expected
    if placement=='adaptive':assert result['adaptive_placement_proposals']==1
    assert p.read_bytes()==original and result['output']
    v,_=read_vertices(result['output']);q=columns(v,('rot_0','rot_1','rot_2','rot_3'))[-2:];s=np.exp(columns(v,('scale_0','scale_1','scale_2'))[-2:]);C=covariances(s,q)
    assert bool(not np.allclose(C[0],C[1]))==bool(expected and not reject_adaptive and not reject_placement)
    if reject_adaptive:
        assert result['transaction']['selected_proposal']==1
        assert result['proposal_profiles'][1]=='shared-fallback'
        assert [x['status'] for x in result['transaction']['proposal_results']]==['rollback','accepted']

    if reject_placement:
        assert result['proposal_profiles'][result['transaction']['selected_proposal']]=='fixed-placement-fallback'
        assert [x['status'] for x in result['transaction']['proposal_results']]==['rollback','rollback','accepted']

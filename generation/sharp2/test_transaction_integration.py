import json
from pathlib import Path
import numpy as np
import pytest
from gaussian_store import GaussianStore
from transaction_core import Rule
from transaction_session import TransactionSession,RasterEvaluator
from hd_transaction import validate_candidate


def state(n=3):
    return dict(ids=np.arange(n,dtype=np.int64),means=np.tile([0.,0.,2.],(n,1)),
                scales=np.ones((n,3))*.1,quats=np.tile([1.,0.,0.,0.],(n,1)),
                opacities=np.ones(n)*.9,colors=np.ones((n,3))*.2)


def renderer(s,c,o):
    col=np.tile(s['colors'].mean(axis=0),(2,2,1))
    return col,np.ones((2,2)),np.ones((2,2))*2,dict(render_ms=1.)


def evaluator(render=renderer):
    return RasterEvaluator(render,{'camera':'test'}, {},np.ones((2,2,3)),np.ones((2,2),bool),np.ones((2,2))*2,tile_size=1)


def test_topology_lineage_and_copy_on_write():
    a=GaussianStore(state()); new=state(2); new['ids'][:]=[3,4]
    b=a.candidate(remove=[1],add=new)
    np.testing.assert_array_equal(b.snapshot()['ids'],[0,2,3,4])
    assert len(a.snapshot()['ids'])==3
    c=b.candidate([3],{'colors':np.ones((1,3))})
    assert c._data['means'] is b._data['means']
    assert c._data['colors'] is not b._data['colors']
    c=c.candidate(remove=[4]); one=state(1);one['ids'][:]=4
    with pytest.raises(ValueError,match='high-water'):c.candidate(add=one)
    with pytest.raises(ValueError):a.candidate(remove=[0,1,2])
    with pytest.raises(ValueError):a.candidate([0],{'colors':np.ones((1,3))},remove=[0])
    with pytest.raises(ValueError):a.candidate([2**64-1],{'colors':np.ones((1,3))})


def test_checkpoint_resume_and_reject_stale_writer(tmp_path):
    e=evaluator(); root=tmp_path/'checkpoints'; t=TransactionSession(state(),e,{'mse':Rule('min',0,0)},checkpoint_dir=root)
    r0=json.loads((root/'head.json').read_text()); other=TransactionSession.resume(root,e)
    def proposal(s):return dict(ids=[0],attributes={'colors':np.full((1,3),.2+.4*s)})
    assert t.attempt_patch(proposal,objective='mse',min_gain=.001)['status']=='accepted'
    head=json.loads((root/'head.json').read_text()); assert head['original_checkpoint']==r0['current_checkpoint']; assert head['revision']==1
    assert head['current_checkpoint']!=head['original_checkpoint']
    with pytest.raises(RuntimeError,match='stale'):other.attempt_patch(proposal,objective='mse',min_gain=.001)
    resumed=TransactionSession.resume(root,e); np.testing.assert_array_equal(resumed.snapshot()['colors'],t.snapshot()['colors'])
    assert resumed.attempt_patch(proposal,objective='mse',min_gain=.001)['status']=='rollback'
    assert json.loads((root/'head.json').read_text())['current_checkpoint']==head['current_checkpoint']
    path=root/(head['current_checkpoint']+'.npz'); path.write_bytes(b'broken')
    with pytest.raises(ValueError,match='integrity'):TransactionSession.resume(root,e)


def test_persistence_failure_and_renderer_exception(tmp_path,monkeypatch):
    root=tmp_path/'checkpoints'; e=evaluator(); t=TransactionSession(state(),e,{'mse':Rule('min',0,0)},checkpoint_dir=root)
    original=(root/'head.json').read_bytes(); before=t.snapshot()
    def proposal(s):return dict(ids=[0],attributes={'colors':np.full((1,3),.8)})
    def fail(*a,**k):raise OSError('injected disk failure')
    monkeypatch.setattr('checkpoint_store.atomic_report',fail)
    with pytest.raises(OSError):t.attempt_patch(proposal,objective='mse',min_gain=.001)
    assert (root/'head.json').read_bytes()==original
    from writer_lock import exclusive_writer
    with exclusive_writer(root/'.writer-lock'): pass
    for k in before:np.testing.assert_array_equal(before[k],t.snapshot()[k])
    def oom(s,c,o):s['colors'][:]=0; raise RuntimeError('injected renderer error')
    e._render=oom
    with pytest.raises(RuntimeError):t.attempt_patch(proposal,objective='mse',min_gain=.001)
    for k in before:np.testing.assert_array_equal(before[k],t.snapshot()[k])


def test_regional_coverage_and_depth_protection(tmp_path):
    def render(s,c,o):
        rgb=np.full((2,2,3),s['x'][0]); a=np.ones((2,2))*.8; d=np.ones((2,2))*2
        if s['x'][0]>.2:
            a[0,0]=.6; a[1,1]=1.;d[0,0]=0
        return rgb,a,d
    e=evaluator(render); t=TransactionSession({'x':np.array([.2])},e,{'mse':Rule('min',0,0)},coverage_tolerance=.001)
    r=t.attempt(lambda s,k:{'x':np.array([.2+.4*k])},objective='mse',min_gain=.001)
    assert r['status']=='rollback'
    assert any('tile_0_0_alpha_mean' in x for x in r['attempts'][0]['reasons'])
    assert any('depth_valid_fraction' in x for x in r['attempts'][0]['reasons'])


def test_hd_final_transaction_cpu(tmp_path):
    s=state();fg=np.ones((2,2),bool);bg=~fg;depth=np.ones((2,2))*2
    c,r=validate_candidate(s,np.ones((3,3))*.6,s['opacities'],renderer,{}, {},np.ones((2,2,3)),fg,bg,depth,tmp_path/'accept')
    assert r['status']=='accepted'; np.testing.assert_allclose(c['colors'],.6)
    for k in ('means','quats','scales','ids','opacities'):np.testing.assert_array_equal(c[k],s[k])
    c,r=validate_candidate(s,np.zeros((3,3)),s['opacities'],renderer,{}, {},np.ones((2,2,3)),fg,bg,depth,tmp_path/'reject')
    assert r['status']=='rollback';np.testing.assert_array_equal(c['colors'],s['colors'])


def test_sparse_undo_commit_and_failure(tmp_path,monkeypatch):
    s=state(8); e=evaluator(); root=tmp_path/'sparse'
    t=TransactionSession(s,e,{'mse':Rule('min',0,0)},checkpoint_dir=root)
    original_buffer=t._store._data['colors']
    patch=lambda strength:dict(ids=[0],attributes={'colors':np.full((1,3),.2+.6*strength)})
    r=t.attempt_patch(patch,objective='mse',min_gain=.001)
    assert r['attempts'][0]['patch_mode']=='sparse_undo' and r['status']=='accepted'
    assert t._store._data['colors'] is original_buffer
    before=t.snapshot(); head=(root/'head.json').read_bytes()
    r=t.attempt_patch(lambda s:dict(ids=[0],attributes={'colors':np.zeros((1,3))}),objective='mse',min_gain=.001)
    assert r['status']=='rollback'
    np.testing.assert_array_equal(t.snapshot()['colors'],before['colors'])
    head=(root/'head.json').read_bytes()
    def fail(*a,**kw): raise OSError('injected disk failure')
    monkeypatch.setattr('checkpoint_store.atomic_report',fail)
    with pytest.raises(OSError):t.attempt_patch(lambda s:dict(ids=[1],attributes={'colors':np.ones((1,3))}),objective='mse',min_gain=.001)
    np.testing.assert_array_equal(t.snapshot()['colors'],before['colors']); assert (root/'head.json').read_bytes()==head


def test_transactional_topology_provenance(tmp_path):
    s=state(3); root=tmp_path/'topology'; t=TransactionSession(s,evaluator(),{'mse':Rule('min',0,0)},checkpoint_dir=root)
    child=state(2); child['ids'][:]=[3,4]; child['colors'][:]=.8
    with pytest.raises(ValueError,match='explicit parents'):
        t.attempt_patch(lambda strength:dict(remove=[0],add=child),objective='mse',min_gain=.001)
    r=t.attempt_patch(lambda strength:dict(remove=[0],add=child,parents={3:[0],4:[0]}),objective='mse',min_gain=.001)
    assert r['status']=='accepted' and r['attempts'][0]['topology']['parents']=={'3':[0],'4':[0]}
    restored=TransactionSession.resume(root,evaluator()); np.testing.assert_array_equal(restored.snapshot()['ids'],[1,2,3,4])
    bad=state(1); bad['ids'][:]=5; bad['colors'][:]=0
    before=restored.snapshot()
    r=restored.attempt_patch(lambda strength:dict(remove=[3,4],add=bad,parents={5:[3,4]}),objective='mse',min_gain=.001)
    assert r['status']=='rollback'
    for key in before:np.testing.assert_array_equal(before[key],restored.snapshot()[key])


def test_previous_revision_retrieval(tmp_path):
    from checkpoint_store import CheckpointStore
    s=state(); root=tmp_path/'revisions'; t=TransactionSession(s,evaluator(),{'mse':Rule('min',0,0)},checkpoint_dir=root)
    t.attempt_patch(lambda strength:dict(ids=[0],attributes={'colors':np.full((1,3),.4)}),objective='mse',min_gain=.001)
    middle=t.snapshot(); t.attempt_patch(lambda strength:dict(ids=[0],attributes={'colors':np.full((1,3),.8)}),objective='mse',min_gain=.001)
    store=CheckpointStore(root)
    for k in s:
        np.testing.assert_array_equal(store.load_revision(0)[k],s[k])
        np.testing.assert_array_equal(store.load_revision(1)[k],middle[k])
        np.testing.assert_array_equal(store.load_revision(2)[k],t.snapshot()[k])
    with pytest.raises(ValueError): store.load_revision(3)


@pytest.mark.parametrize("normal_mode",["absent","explicit","automatic","legacy"] )
def test_actual_hd_worker_export_with_injected_cpu_raster(tmp_path,normal_mode):
    import torch
    from PIL import Image
    from direct_gs import save
    from pipeline import Cache
    from refine_surface import run
    from refine_direct import rgb_from_sh,RGB_FIELDS
    from ply_audit import read_vertices,columns
    from checkpoint_store import CheckpointStore
    job=tmp_path/'job'; (job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    ply=job/'PLY/000000.ply';save(ply,np.array([[0,0,2],[.1,0,2]],np.float32),np.full((2,3),64,np.uint8),np.full((2,3),.1,np.float32),np.tile(np.array([[1.,0,0,0]],np.float32),(2,1)))
    original=ply.read_bytes()
    Image.fromarray(np.full((4,4,3),200,np.uint8)).save(job/'cache/000000.png')
    np.savez(job/'cache/000000.npz',depth=np.full((4,4),2,np.float32))
    Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=4,height=4,focal_px=20)])))
    class MockRaster:
        version='synthetic_cpu_test'
        def __call__(self,means,quats,scales,opacity,colors,view,K,w,h,**options):
            a=opacity.mean(); rgb=(colors.mean(dim=0)*a).expand(1,h,w,3)
            if options.get('render_mode')=='RGB+ED':
                d=means[:,2].mean().expand(1,h,w,1); rgb=torch.cat((rgb,d),dim=-1)
            return rgb,a.expand(1,h,w,1),{}
    normal_path=None
    if normal_mode!='absent':
        from metric_integrity import digest
        (job/'semantic').mkdir(); path=job/'semantic/000000.normals.npz'
        normals=np.zeros((4,4,3),np.float32);normals[...,2]=-1
        kwargs={} if normal_mode=='legacy' else dict(image_sha256=digest(job/'cache/000000.png'),normal_convention='camera_xyz_aligned',normal_source='synthetic')
        np.savez(path,normals=normals,**kwargs)
        if normal_mode=='explicit':normal_path=path
    result=run(job,steps=4,backend=MockRaster(),device='cpu',visibility=True,normal_map=normal_path)
    assert result['status']=='improved' and result['validation_device']=='cpu'
    assert result['transaction']['status']=='accepted'; assert ply.read_bytes()==original
    pointer=json.loads((job/'hd_refinement.json').read_text()); assert pointer['output']==result['output']
    root=Path(result['transaction_head']).parent; final=CheckpointStore(root).load_revision(1)
    v,_=read_vertices(Path(result['output'])); np.testing.assert_allclose(rgb_from_sh(columns(v,RGB_FIELDS)),final['colors'],atol=1e-6)
    assert (root.parent/'after.png').is_file() and (root.parent/'proposal.png').is_file()
    assert result['visibility']['visible_count']==2
    with np.load(result['visibility']['path'],allow_pickle=False) as scores:
        assert scores['visible_mass'].shape==(2,)
        assert scores['weighted_residual'].sum()>0
        assert scores['footprint_status'].shape==(2,)
        assert np.isfinite(scores['priority']).all()
        assert result['visibility']['footprint']['depth_grid']==[4,4]
        assert result['visibility']['footprint']['diagnostic_only'] is True
        assert scores['footprint_bound_valid'].shape==(2,)
        assert scores['external_normal'].shape==(2,3)
        assert scores['depth_normal'].shape==(2,3)
        assert scores['neighborhood_queried'].all()
        assert scores['neighborhood_complete'].all()
        assert scores['neighborhood_overlap_count'].tolist()==[1,1]
        assert scores['neighborhood_external_normal_observed_count'].shape==(2,)
        assert result['visibility']['neighborhood']['complete_count']==2
        normal_report=result['visibility']['surface_evidence']['normal_map']
        if normal_mode in ('explicit','automatic'):
            assert normal_report['source']=='synthetic'
            assert np.isfinite(scores['external_normal']).all()
        else:
            assert normal_report['source']=='depth_only'
            assert np.isnan(scores['external_normal']).all()
        if normal_mode=='legacy':assert 'ignored_automatic_map' in normal_report
    del v

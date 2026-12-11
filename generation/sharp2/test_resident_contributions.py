import numpy as np
import pytest
from resident_raster import ResidentAttributes
from contribution_weights import attribute
from writer_lock import exclusive_writer
from test_transaction_integration import state


def test_resident_retry_and_fixed_geometry():
    torch=pytest.importorskip('torch')
    s=state(16); r=ResidentAttributes(s,torch,'cpu')
    before=r.uploaded_bytes; ids=id(r.gpu['means']); color=id(r.gpu['colors'])
    trial={k:v.copy() for k,v in s.items()}; trial['colors'][3]=.8
    r.sync(trial)
    assert r.last_upload_bytes==20 and r.uploaded_bytes==before+20
    assert id(r.gpu['means'])==ids and id(r.gpu['colors'])==color
    r.sync(s); np.testing.assert_allclose(r.gpu['colors'].numpy(),s['colors'])
    r.sync(s); assert r.last_upload_bytes==0
    trial['means'][0,0]+=1
    with pytest.raises(ValueError,match='fixed geometry'): r.sync(trial)


def test_contribution_occlusion_and_mass():
    torch=pytest.importorskip('torch')
    # Front alpha .75; rear alpha .8 => rear contribution .2. Third is hidden.
    weights=torch.tensor([[[.75,.2,0.],[.0,.4,0.]]])
    c=torch.tensor([[.2,.3,.4],[.7,.6,.5],[1.,1.,1.]])
    def render(colors): return weights@colors,weights.sum(-1)
    target=torch.ones((1,2,3)); mask=torch.tensor([[True,False]])
    scores=attribute(render,c,target,mask,torch)
    np.testing.assert_allclose(scores['visible_mass'],[.75,.2,0],atol=1e-6)
    err=float((render(c)[0][0,0]-1).abs().mean())
    np.testing.assert_allclose(scores['weighted_residual'],[.75*err,.2*err,0],atol=1e-6)
    def bad(colors):
        rgb,a=render(colors); return rgb,a*.5
    with pytest.raises(RuntimeError,match='alpha mass'): attribute(bad,c,target,mask,torch)


def test_lock_recovers_after_exception_and_process_exit(tmp_path):
    import subprocess,sys
    p=tmp_path/'lock'
    with pytest.raises(RuntimeError,match='injected'):
        with exclusive_writer(p):
            with pytest.raises(RuntimeError,match='active'):
                with exclusive_writer(p): pass
            raise RuntimeError('injected')
    with exclusive_writer(p): pass
    script='from writer_lock import exclusive_writer; import os,sys; c=exclusive_writer(sys.argv[1]); c.__enter__(); os._exit(0)'
    subprocess.run([sys.executable,'-c',script,str(p)],check=True)
    with exclusive_writer(p): pass


def test_sparse_checkpoint_chain_and_corruption(tmp_path):
    from checkpoint_store import CheckpointStore
    s=state(2048); root=tmp_path/'delta'; store=CheckpointStore(root)
    head=store.publish(s,{'revision':0},expected=None)
    original=head['current_checkpoint']; copies=[{k:v.copy() for k,v in s.items()}]
    for i in range(1,10):
        s['colors'][i]=.3+i*.01
        head=store.publish(s,{'revision':i},expected=head)
        copies.append({k:v.copy() for k,v in s.items()})
    delta=root/(head['revisions']['1']+'.npz')
    with np.load(delta,allow_pickle=False) as data:
        assert store._DELTA in data.files
    assert delta.stat().st_size<(root/(original+'.npz')).stat().st_size/5
    with np.load(root/(head['revisions']['8']+'.npz'),allow_pickle=False) as data:
        assert store._DELTA not in data.files
    for i in range(10):
        for k,v in store.load_revision(i).items(): np.testing.assert_array_equal(v,copies[i][k])
    delta.write_bytes(b'broken')
    with pytest.raises(ValueError,match='integrity'): store.load_revision(7)
    np.testing.assert_array_equal(store.load_revision(9)['colors'],s['colors'])

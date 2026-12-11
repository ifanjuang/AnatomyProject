import json
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image
from enhanced_ply import write, inspect, to_srgb, to_linear
from refine_topology import run
from test_loss_aware_topology import state, scene_render
from reference_raster import ReferenceRaster
from pipeline import Cache
from metric_artifacts import record
from ply_audit import columns
from refine_direct import rgb_from_sh,RGB_FIELDS


def fixture(tmp):
    job=tmp/'job'; (job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state(1);s['scales'][0]=[.10,.07,.004];s['opacities'][0]=.45
    p=job/'PLY/000000.ply';write(p,s,180,96,96)
    t={k:v.copy() for k,v in s.items()};t['colors'][0]=[.9,.05,.1]
    rr,c,o=scene_render(t,96); rgb,_=rr(c,o)
    Image.fromarray((to_srgb(rgb.numpy())*255).round().astype(np.uint8)).save(job/'cache/000000.png')
    depth=np.full((96,96),2,np.float32);np.savez(job/'cache/000000.npz',depth=depth)
    Cache(job).commit('cache',['000000.png','000000.npz'])
    m=dict(name='000000',width=96,height=96,focal_px=180,frame=0)
    (job/'animation.json').write_text(json.dumps(dict(quality='enhanced',sampling=None,kind='image',metric_scale=1,frames=[m])))
    (job/'metric_local.json').write_text(json.dumps(dict(views=[record(job,0,'000000',depth,180,m)])))
    return job,p,s


def test_native_roundtrip_and_camera(tmp_path):
    j,p,s=fixture(tmp_path);v,m=inspect(p,180,96,96)
    np.testing.assert_allclose(to_linear(rgb_from_sh(columns(v,RGB_FIELDS))),s['colors'],atol=2e-7)
    with pytest.raises(ValueError,match='camera mismatch'):inspect(p,181,96,96)
    assert m['frame'].tolist()==[1,1]


def test_enhanced_worker_real_raster(tmp_path):
    j,p,s=fixture(tmp_path);original=p.read_bytes()
    r=run(j,enhanced=True,device='cpu',backend=ReferenceRaster(),contextual=True,loss_aware=True,max_new=0,fit_steps=32,max_edits=1,color_solver='cached')
    assert r['status']=='accepted' and r['color_space']=='linearRGB' and r['final_count']==1
    from vr_asset import validate
    assert r['vr_asset_error'] is None and validate(r['vr_asset'])['count']==1
    v,m=inspect(r['output'],180,96,96)
    assert to_linear(rgb_from_sh(columns(v,RGB_FIELDS)))[0,0]>.7
    assert p.read_bytes()==original


def test_unknown_native_metadata_fails(tmp_path):
    j,p,s=fixture(tmp_path);data=bytearray(p.read_bytes());data[-4]=1;p.write_bytes(data)
    with pytest.raises(ValueError,match='unsupported SHARP metadata'):inspect(p,180,96,96)


def test_provenance_mismatch(tmp_path):
    j,p,s=fixture(tmp_path);m=json.loads((j/'metric_local.json').read_text());m['views'][0]['sha256']['ply']='0'*64;(j/'metric_local.json').write_text(json.dumps(m))
    with pytest.raises(ValueError,match='provenance mismatch'):run(j,enhanced=True,device='cpu',backend=ReferenceRaster())


def test_native_topology_preserves_encoded_unchanged_rows(tmp_path):
    j,p,s=fixture(tmp_path);v,_=inspect(p,180,96,96)
    # Make the original logit finite but FP32 sigmoid saturated. This occurs
    # in native SHARP and must never force an unrelated opacity rewrite.
    offset=v.offset;dtype=v.dtype;del v
    q=np.memmap(p,dtype=dtype,mode='r+',offset=offset,shape=(1,));q['opacity']=25.;q.flush();del q
    v,_=inspect(p,180,96,96);s['opacities'][0]=1.
    other={k:x.copy() for k,x in s.items()};other['colors'][0]=[.1,.2,.3]
    dest=tmp_path/'candidate.ply';write(dest,other,180,96,96,source_vertices=v,original_state=s)
    a,_=inspect(dest,180,96,96);assert a['opacity'][0]==25.
    for k in v.dtype.names:
        if k not in RGB_FIELDS:np.testing.assert_array_equal(a[k],v[k])
    with pytest.raises(ValueError,match='non-exportable'):write(tmp_path/'bad.ply',other,180,96,96)


def test_native_split_updates_metadata_and_keeps_source(tmp_path):
    j,p,s=fixture(tmp_path);v,_=inspect(p,180,96,96);source=p.read_bytes()
    from topology_moments import multi_split
    children=multi_split(s,0,np.array([0,0,1.]),count=4,start_id=1)['add']
    out=tmp_path/'split.ply';write(out,children,180,96,96,source_vertices=v,original_state=s)
    a,m=inspect(out,180,96,96);assert len(a)==4 and m['frame'].tolist()==[1,4]
    np.testing.assert_allclose(m['disparity'],np.quantile(1/children['means'][:,2],[.1,.9]))
    assert p.read_bytes()==source


def test_controller_stage_failure_retains_base(tmp_path,monkeypatch):
    import engine
    j,p,s=fixture(tmp_path);original=p.read_bytes();calls=[]
    def fail(cmd):calls.append(cmd);return SimpleNamespace(returncode=1)
    monkeypatch.setattr(engine.subprocess,'run',fail)
    a=SimpleNamespace(enhanced_topology=True,topology_max_new=3,topology_groups=2,topology_max_mp=1.)
    engine.run_enhanced_topology_stage(a,j)
    assert '--enhanced' in calls[0] and '--geometry-refine' in calls[0]
    assert json.loads((j/'topology_refinement.json').read_text())['base_retained']
    assert p.read_bytes()==original


@pytest.mark.parametrize('solver',['gradient','lm'])
def test_native_worker_split_real_raster(tmp_path,solver):
    j,p,s=fixture(tmp_path);original=p.read_bytes()
    from topology_moments import multi_split
    children=multi_split(s,0,np.array([0,0,1.]),count=4,start_id=1)['add']
    children['colors'][:]=[[.9,.05,.1],[.05,.9,.1],[.1,.05,.9],[.85,.85,.05]]
    rr,c,o=scene_render(children,96);rgb,_=rr(c,o)
    Image.fromarray((to_srgb(rgb.numpy())*255).round().astype(np.uint8)).save(j/'cache/000000.png')
    Cache(j).commit('cache',['000000.png','000000.npz'])
    m=json.loads((j/'animation.json').read_text())['frames'][0]
    (j/'metric_local.json').write_text(json.dumps(dict(views=[record(j,0,'000000',np.full((96,96),2,np.float32),180,m)])))
    r=run(j,enhanced=True,device='cpu',backend=ReferenceRaster(),contextual=True,loss_aware=True,max_new=3,fit_steps=32,max_edits=1,color_solver='cached',child_normals='shared',geometry_refine=solver=='lm',geometry_solver=solver)
    assert r['status']=='accepted' and r['final_count']==4
    from vr_asset import validate
    from pathlib import Path
    m=validate(r['vr_asset']);assert m['count']==4 and r['vr_asset_error'] is None
    np.testing.assert_array_equal(np.fromfile(Path(r['vr_asset']).parent/m['ids']['file'],dtype='<u8'),[1,2,3,4])
    if solver=='lm':
        assert r['geometry_solver']=='lm' and r['geometry_solver_reports']
        assert any(d['lm_probe_calls']>0 for d in r['geometry_solver_reports'])
        assert any(a['profile'].endswith('-geometry-lm') for d in r['transaction']['decisions'] for a in d['alternatives'])
    _,meta=inspect(r['output'],180,96,96);assert meta['frame'].tolist()==[1,4]
    assert p.read_bytes()==original


def test_controller_lm_flag(tmp_path,monkeypatch):
    import engine
    calls=[]
    monkeypatch.setattr(engine.subprocess,'run',lambda cmd: calls.append(cmd) or SimpleNamespace(returncode=1))
    a=SimpleNamespace(enhanced_topology=True,topology_geometry_solver='lm',topology_max_new=3,topology_groups=2,topology_max_mp=1.)
    engine.run_enhanced_topology_stage(a,tmp_path)
    assert calls[0][calls[0].index('--geometry-solver')+1]=='lm'
    with pytest.raises(ValueError,match='requires Enhanced topology'):
        engine.validate_enhanced_topology(SimpleNamespace(enhanced_topology=False,topology_geometry_solver='lm'))


def test_vr_asset_multisource_export_and_failure_isolation(tmp_path,monkeypatch):
    import vr_asset
    j,p,s=fixture(tmp_path);original=p.read_bytes()
    options=dict(enhanced=True,device='cpu',backend=ReferenceRaster(),contextual=True,loss_aware=True,max_new=0,fit_steps=32,max_edits=1,color_solver='cached',split_placement='multisource')
    r=run(j,**options);assert r['status']=='accepted' and r['vr_asset_error'] is None
    assert 'normals' in vr_asset.validate(r['vr_asset'])
    def fail(*args,**kw):raise OSError('simulated handoff failure')
    monkeypatch.setattr(vr_asset,'publish',fail)
    r=run(j,**options);assert r['status']=='accepted' and r['vr_asset'] is None
    assert r['vr_asset_error']=='simulated handoff failure'
    inspect(r['output'],180,96,96)
    assert p.read_bytes()==original

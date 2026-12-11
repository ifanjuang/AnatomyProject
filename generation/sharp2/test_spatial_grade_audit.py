"""Synthetic CPU geometry and real sealed-file roundtrip; no visibility claim."""
import json
import numpy as np
import pytest
from PIL import Image
from spatial_grade_audit import diagnose,run
from enhanced_ply import inspect,write,write_similarity
from native_reference import publish
from metric_artifacts import record
from metric_integrity import digest
from pipeline import Cache
from test_loss_aware_topology import state


def scene(h=32,w=48):
    f=80.;v,u=np.meshgrid(np.arange(h)+.5,np.arange(w)+.5,indexing='ij')
    # Nonzero log relief along both axes, with no discontinuity.
    z=2*np.exp(.006*u+.004*v)
    first=np.stack(((u-w/2)*z/f,(v-h/2)*z/f,z),axis=-1)
    a=np.stack((first,first*1.25)).astype(np.float32)
    return a,z.astype(np.float32),f


def test_similarity_and_local_relief_no_false_compression():
    a,z,f=scene();b=a*1.2
    r,m=diagnose(a,b,z*1.2,f,tiles=2)
    assert r['tile_scale']['pooled_scale']==pytest.approx(1.2,rel=1e-6)
    assert r['tile_scale']['equal_tile_scale']==pytest.approx(1.2,rel=1e-6)
    assert r['tile_scale']['eligible_tiles']==4
    assert r['paired']['prior_pixel_coverage']==1.
    for axis in ('x','y'):
        np.testing.assert_allclose(m['native_grid_relief_ratio_'+axis],1.,atol=5e-5)
        assert r['relief']['axes'][axis]['near_flat_fraction']==0.
    assert not r['metric_validated'] and not r['visibility_validated']


def test_flattening_localized_and_missing_not_filled():
    a,z,f=scene();d=z.copy();d[0,:]=np.nan;d[:,24:]=np.nan
    b=a*(2.5/z)[None,:,:,None]
    r,m=diagnose(a,b,d,f,tiles=2)
    assert np.isnan(m['grade_log_error'][0]).all() and np.isnan(m['grade_log_error'][:,24:]).all()
    for axis in ('x','y'):
        assert r['relief']['axes'][axis]['comparable_edges']>0
        assert r['relief']['axes'][axis]['near_flat_fraction']==1.
    assert np.isnan(m['native_grid_relief_ratio_x'][:,24:]).all()
    # Row projection drift is a hard provenance failure, not a local warp.
    b[...,0]+=b[...,2]*.03
    with pytest.raises(ValueError,match='camera mismatch'):diagnose(a,b,d,f)


def test_layer_ratio_mismatch_rejected():
    a,z,f=scene();b=a.copy();b[1]*=1.1
    with pytest.raises(ValueError,match='layer ratio'):diagnose(a,b,z,f)


def sealed_job(tmp):
    a,z,f=scene();h,w=z.shape;job=tmp/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir();(job/'geometry_checks').mkdir()
    Image.fromarray(np.zeros((h,w,3),np.uint8)).save(job/'cache/000000.png')
    prior=z*1.2;np.savez(job/'cache/000000.npz',depth=prior)
    Cache(job).commit('cache',['000000.png','000000.npz'])
    s=state(a.size//3);s['means']=a.reshape(-1,3).copy()
    native_report=dict(grid_lhw=list(a.shape[:3]),native_global_scale=.85,status='passed',method='native_composer_metric_grade')
    publish(job,'000000',s,f,(h,w),native_report,lambda g,f,hw,p:write(p,g,f,hw[1],hw[0]))
    c={**s,'means':s['means']*1.2,'scales':s['scales']*1.2};p=job/'PLY/000000.ply';write(p,c,f,w,h)
    m=dict(name='000000',width=w,height=h,focal_px=f,frame=0)
    (job/'animation.json').write_text(json.dumps(dict(quality='enhanced',sampling=None,kind='image',metric_scale=1,frames=[m])))
    (job/'metric_local.json').write_text(json.dumps(dict(views=[record(job,0,'000000',prior,f,m)])))
    (job/'geometry_checks/000000.json').write_text(json.dumps(dict(sharp_injection_scale=native_report,effective_gaussian_scale=1.)))
    return job,p,f,w,h


def test_read_only_file_roundtrip_and_scale_only_export(tmp_path):
    job,p,f,w,h=sealed_job(tmp_path);native=job/'native_reference/000000.ply';before={x:digest(x) for x in (native,p)}
    out=tmp_path/'audit';r=run(job,'000000',out,export_scale_only=True)
    assert r['output_status']=='complete' and r['scale_only_candidate']['status']=='comparison_only'
    assert before=={x:digest(x) for x in before}
    dest=out/r['scale_only_candidate']['path'];v,_=inspect(native,f,w,h,mmap=False);b,_=inspect(dest,f,w,h,mmap=False)
    for key in ('x','y','z'):np.testing.assert_allclose(b[key],v[key]*1.2,rtol=2e-6)
    for key in ('scale_0','scale_1','scale_2'):np.testing.assert_allclose(b[key],v[key]+np.log(1.2),rtol=2e-6)
    for key in ('f_dc_0','f_dc_1','f_dc_2','opacity','rot_0','rot_1','rot_2','rot_3'):np.testing.assert_array_equal(b[key],v[key])
    assert r['maps_sha256']==digest(out/'maps.npz')
    with np.load(out/'maps.npz',allow_pickle=False) as m:assert m['grade_log_error'].shape==(h,w)
    with Image.open(out/'grade_log_error.png') as im:assert im.mode=='RGBA' and im.size==(w,h)
    with pytest.raises(FileExistsError):run(job,'000000',out)
    with pytest.raises(ValueError,match='outside'):run(job,'000000',job/'bad')
    native.write_bytes(native.read_bytes()+b'x')
    with pytest.raises(ValueError,match='integrity'):run(job,'000000',tmp_path/'tampered')


def test_similarity_never_overwrites_or_maps_candidate(tmp_path,monkeypatch):
    job,p,f,w,h=sealed_job(tmp_path);before=digest(p);dest=tmp_path/'scale.ply'
    monkeypatch.setattr(np,'memmap',lambda *a,**k:pytest.fail('transaction must not mmap'))
    write_similarity(p,dest,f,w,h,1.3)
    with pytest.raises(FileExistsError):write_similarity(p,dest,f,w,h,1.4)
    with pytest.raises(FileExistsError):write_similarity(p,p,f,w,h,1.3)
    assert digest(p)==before
    assert not list(tmp_path.glob('*.partial.ply'))

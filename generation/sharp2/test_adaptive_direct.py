import numpy as np
import pytest
from camera_contract import intrinsics
from direct_anatomy import build
from adaptive_direct import refine,compare_renders


def scene():
    h,w=24,32;y,x=np.indices((h,w));z=np.full((h,w),2,np.float32);a=np.ones_like(z);rgb=np.full((h,w,3),128,np.uint8)
    rgb[:,16:,0]=np.where(x[:,16:]%4<2,30,225)
    return z,a,rgb,intrinsics(50,(h,w))


def test_selective_replacement_and_shrink():
    z,a,rgb,K=scene();d,_=build(z,a,rgb,K,stride=4);r,p,s=refine(d,z,a,rgb,K,stride=4)
    assert s['replaced_parents']==24 and s['final_count']==len(d['uv'])+3*24
    assert s['median_world_tangent_scale_ratio']==pytest.approx(.5,rel=1e-5)
    assert s['geometry_trigger_parents']==0
    assert len(np.unique(r['uv'],axis=0))==len(r['uv'])
    np.testing.assert_array_equal(r['rgb'],rgb[r['uv'][:,1],r['uv'][:,0]])
    assert np.all(r['means'][:,2]==2)
    assert np.all(r['uv'][p['level']==1,0]>=16)
    assert np.count_nonzero(p['level']==1)==4*s['replaced_parents']
    assert np.all(r['scales'][p['level']==1,:2]<d['scales'][0,:2])
    np.testing.assert_array_equal(r['scales'][p['level']==0],d['scales'][d['uv'][:,0]<16])


def test_budget_and_protection():
    z,a,rgb,K=scene();a[1,17]=0;z[:,22:]*=2
    d,_=build(z,a,rgb,K,stride=4);r,p,s=refine(d,z,a,rgb,K,stride=4,max_points=len(d['uv'])+7)
    assert len(r['uv'])<=len(d['uv'])+7 and s['replaced_parents']<=2
    assert not np.any((p['parent_uv']==[16,0]).all(1)&(p['level']==1))
    assert not np.any((p['parent_uv'][:,0]==20)&(p['level']==1))
    r,p,s=refine(d,z,a,rgb,K,stride=4,max_points=len(d['uv']))
    for k in d:np.testing.assert_array_equal(r[k],d[k])


def test_scale_equivariance_and_invalid():
    z,a,rgb,K=scene();d,_=build(z,a,rgb,K,stride=4);r,p,s=refine(d,z,a,rgb,K,stride=4)
    q,_=build(z*3,a,rgb,K,stride=4);b,_,_=refine(q,z*3,a,rgb,K,stride=4)
    np.testing.assert_array_equal(r['uv'],b['uv']);np.testing.assert_allclose(b['scales'],r['scales']*3,rtol=2e-6)
    with pytest.raises(ValueError):refine(d,z,a,rgb,K,stride=1)
    with pytest.raises(ValueError,match='does not match'):refine(d,z*2,a,rgb,K,stride=4)


def test_geometry_trigger_without_texture():
    z,a,rgb,K=scene();rgb[:]=100;y,x=np.indices(z.shape);z+=.04*np.sin(x*np.pi/4).astype(np.float32)
    d,_=build(z,a,rgb,K,stride=4);r,p,s=refine(d,z,a,rgb,K,stride=4,geometry_threshold=.03)
    assert s['geometry_trigger_parents']>0 and s['color_trigger_parents']==0 and s['replaced_parents']>0
    np.testing.assert_allclose(r['means'][:,2],z[r['uv'][:,1],r['uv'][:,0]])


def test_render_gate(tmp_path):
    from direct_anatomy_render import render_views
    from reference_raster import ReferenceRaster
    z,a,rgb,K=scene();d,_=build(z,a,rgb,K,stride=4);r,p,s=refine(d,z,a,rgb,K,stride=4)
    f=tmp_path/'base';g=tmp_path/'candidate';f.mkdir();g.mkdir()
    v=render_views(d,K,z.shape,f,backend=ReferenceRaster(),angles=(0,30),pivot_z=2)
    w=render_views(r,K,z.shape,g,backend=ReferenceRaster(),angles=(0,30),pivot_z=2)
    report=compare_renders(f,g,v,w,rgb,a)
    assert report['source']['mse_after']<report['source']['mse_before']
    assert report['native_raster'] and not report['geometry_published']
    w['pivot_z']=3
    with pytest.raises(ValueError,match='cameras'):compare_renders(f,g,v,w,rgb,a)


def test_opacity_retry(tmp_path):
    from demo_adaptive_direct import demo
    import json
    out=tmp_path/'demo';g=demo(out);r=json.loads((out/'report.json').read_text())
    assert r['raw_gate']['status']=='diagnostic_gate_not_passed'
    assert g['status']=='diagnostic_gate_passed' and r['opacity_trial_factor']==.9
    assert all(v['lost_covered']==0 for v in g['views'])
    from adaptive_direct import attenuate_children
    z,a,rgb,K=scene();d,_=build(z,a,rgb,K,stride=4);c,p,_=refine(d,z,a,rgb,K,stride=4);b=attenuate_children(c,p)
    for k in c:
        if k!='opacities':np.testing.assert_array_equal(b[k],c[k])
    np.testing.assert_array_equal(b['opacities'][p['level']==0],c['opacities'][p['level']==0])
    np.testing.assert_allclose(b['opacities'][p['level']==1],c['opacities'][p['level']==1]*.9)


def test_adaptive_qualification(tmp_path):
    from test_hd_anatomy import fixture
    from hd_context import prepare,load
    from metric_integrity import digest
    from qualify_direct_anatomy import run
    job,_,_,_=fixture(tmp_path);ctx=tmp_path/'hd';prepare(job,ctx,0);r,image,K=load(ctx);h,w=r['target_hw']; y,x=np.indices((h,w));z=(2+.001*x).astype(np.float32)
    pts=np.stack(((x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z),-1).astype(np.float32)
    mask=tmp_path/"mask.npz"; a=np.ones_like(z); a[:2,:]=0
    np.savez(mask,alpha=a,image_sha256=digest(image),context_sha256=digest(ctx/"context.json"))
    raw=tmp_path/'raw.npz'
    np.savez(raw,points=pts,alpha=a,mask_sha256=digest(mask),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=1.,model_id='synthetic',model_revision='synthetic',image_sha256=digest(image),raw_inference_hw=[h,w])
    out=tmp_path/'sapiens';r=run(ctx,raw,out,stride=2,adaptive=True,subject_mask=mask);v=r['variants']['sapiens_rgb']['adaptive']
    assert r['status']=='diagnostic_complete' and v['paired_gate']['status']=='not_run'
    assert v['preferred_diagnostic']=='baseline' and (out/v['ply']).is_file()
    with np.load(out/'sapiens_rgb/adaptive/samples.npz') as d:assert len(d['uv'])==v['final_count']


def test_oversize_children_retains_parent():
    z,a,rgb,K=scene();d,_=build(z,a,rgb,K,stride=4,sigma=.3);r,p,s=refine(d,z,a,rgb,K,stride=4)
    assert s['rejected_size_parents']==s['budget_selected'] and s['replaced_parents']==0
    for k in d:np.testing.assert_array_equal(r[k],d[k])

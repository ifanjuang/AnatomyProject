import numpy as np
import pytest
from direct_anatomy import build
from structure_direct import refine_structure,regional_gate,_projected
from test_adaptive_direct import scene

@pytest.mark.parametrize('kind,config',[('x','2x1'),('y','1x2'),('xy','2x2')])
def test_directional(kind,config):
    z,a,rgb,K=scene();y,x=np.indices(z.shape);rgb[:]=128
    if 'x' in kind:rgb[...,0]=np.where(x%4<2,30,225)
    if 'y' in kind:rgb[...,1]=np.where(y%4<2,30,225)
    b,_=build(z,a,rgb,K,stride=4);d,p,r=refine_structure(b,z,a,rgb,K,stride=4)
    assert r['config_counts'][config]==len(b['uv']); assert len(np.unique(d['uv'],axis=0))==len(d['uv'])
    np.testing.assert_array_equal(d['rgb'],rgb[d['uv'][:,1],d['uv'][:,0]])
    np.testing.assert_allclose(d['means'][:,2],2)
    C=_projected(d,np.arange(len(d['uv'])),K);B=_projected(b,np.arange(len(b['uv'])),K)
    expected=np.array([.25 if 'x' in kind else 1,.25 if 'y' in kind else 1])
    np.testing.assert_allclose(np.diagonal(C,axis1=1,axis2=2)/np.diagonal(B,axis1=1,axis2=2).mean(0),np.broadcast_to(expected,(len(C),2)),rtol=2e-6)


def test_budget_protection_scale():
    z,a,rgb,K=scene();a[1,17]=0;z[:,22:]*=2
    b,_=build(z,a,rgb,K,stride=4);d,p,r=refine_structure(b,z,a,rgb,K,stride=4,max_points=len(b['uv'])+5)
    assert len(d['uv'])<=len(b['uv'])+5
    assert not np.any((p['parent_uv']==[16,0]).all(1)&(p['level']==1))
    assert not np.any((p['parent_uv'][:,0]==20)&(p['level']==1))
    bb,_=build(z*3,a,rgb,K,stride=4);dd,pp,rr=refine_structure(bb,z*3,a,rgb,K,stride=4,max_points=len(bb['uv'])+5)
    # With a saturated budget and equal-score families, tie order may differ on curved cells.
    assert rr['final_count']==r['final_count'];assert rr['config_counts']==r['config_counts']
    d,p,r=refine_structure(b,z,a,rgb,K,stride=4,max_points=len(b['uv']))
    for k in b:np.testing.assert_array_equal(b[k],d[k])
    with pytest.raises(ValueError,match='does not match'):refine_structure(b,z*2,a,rgb,K,stride=4)


def test_reject_oversized():
    z,a,rgb,K=scene();b,_=build(z,a,rgb,K,stride=4,sigma=.3);d,p,r=refine_structure(b,z,a,rgb,K,stride=4)
    assert r['rejected_families']==r['budget_selected'] and r['replaced_parents']==0
    for k in b:np.testing.assert_array_equal(b[k],d[k])


def test_geometry_no_texture():
    z,a,rgb,K=scene();rgb[:]=128;y,x=np.indices(z.shape);z+=.04*np.sin(x*np.pi/4).astype(np.float32)
    b,_=build(z,a,rgb,K,stride=4);d,p,r=refine_structure(b,z,a,rgb,K,stride=4,geometry_threshold=.03)
    assert r['replaced_parents']>0
    np.testing.assert_allclose(d['means'][:,2],z[d['uv'][:,1],d['uv'][:,0]])


def test_regional_gate_detects_local_loss(tmp_path):
    from PIL import Image
    h=w=64;rgb=np.full((h,w,3),128,np.uint8);a=np.ones((h,w),np.float32)
    b=tmp_path/'b';c=tmp_path/'c';b.mkdir();c.mkdir()
    b_rgb=rgb.copy();b_rgb[8:,:]=170;c_rgb=rgb.copy();c_rgb[:8,:8]=220
    v=dict(grid_hw=[h,w],K_half_pixel=np.eye(3).tolist(),pivot_z=2.,backend='test',views=[dict(yaw=0,rgb='rgb.png',alpha='alpha.png')])
    for p,r in [(b,b_rgb),(c,c_rgb)]:Image.fromarray(r).save(p/'rgb.png');Image.fromarray(np.full((h,w),255,np.uint8)).save(p/'alpha.png')
    g=regional_gate(b,c,v,v,rgb,a);assert g['source']['relative_improvement']>.5 and g['regional_source']['regressed_tiles']>0 and g['status']=='diagnostic_gate_not_passed'


def test_integration(tmp_path):
    from test_hd_anatomy import fixture
    from hd_context import prepare,load
    from metric_integrity import digest
    from qualify_direct_anatomy import run
    job,_,_,_=fixture(tmp_path);ctx=tmp_path/'hd';prepare(job,ctx,0);r,image,K=load(ctx);h,w=r['target_hw']; y,x=np.indices((h,w));z=(2+.001*x).astype(np.float32)
    pts=np.stack(((x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z),-1).astype(np.float32)
    mask=tmp_path/"mask.npz"; a=np.ones_like(z); a[:2,:]=0
    np.savez(mask,alpha=a,image_sha256=digest(image),context_sha256=digest(ctx/"context.json"))
    raw=tmp_path/'raw.npz';np.savez(raw,points=pts,alpha=a,mask_sha256=digest(mask),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=1.,model_id='synthetic',model_revision='synthetic',image_sha256=digest(image),raw_inference_hw=[h,w])
    out=tmp_path/'sapiens';r=run(ctx,raw,out,stride=2,adaptive=True,structure=True,subject_mask=mask);v=r['variants']['sapiens_rgb'];assert v['structure']['paired_gate']['status']=='not_run' and v['quality_comparison']['preferred_diagnostic']=='baseline' and (out/v['structure']['ply']).is_file()

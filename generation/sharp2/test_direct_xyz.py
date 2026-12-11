import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from camera_contract import intrinsics
from direct_xyz import build_xyz, build_depth


def scene():
    h,w=24,32
    y,x=np.indices((h,w)); K=intrinsics(160,(h,w))
    z=(2/(1-.2*(x-K[0,2])/160)).astype(np.float32)
    rgb=np.stack((x*5,y*7,((x+y)%2)*255),-1).astype(np.uint8)
    p=(np.stack((x,y,np.ones_like(x)),-1)@np.linalg.inv(K).T*z[...,None]).astype(np.float32)
    return p,z,np.ones_like(z),rgb,K


def test_native_xyz_preserves_off_ray_centers_and_rgb():
    p,z,a,rgb,K=scene(); p[...,0]+=.08; p[...,1]+=.03*np.sin(p[...,0]*8)
    original=p.copy(); d=build_xyz(p,a,rgb,a>0,1,K=K)
    x,y=d['uv'].T
    np.testing.assert_array_equal(d['means'],p[y,x])
    np.testing.assert_array_equal(d['rgb'],rgb[y,x]); np.testing.assert_array_equal(p,original)
    reproj=d['means']@K.T; assert np.median(np.abs(reproj[:,0]/reproj[:,2]-x))>1
    assert (d['scales']>0).all(); assert np.all(d['scales'][:,2]<d['scales'][:,1])
    np.testing.assert_allclose(np.linalg.norm(d['quats'],axis=1),1,atol=1e-6)
    R=Rotation.from_quat(d['quats'][:,[1,2,3,0]]).as_matrix()
    np.testing.assert_allclose(np.abs((R[:,:,2]*d['normal']).sum(1)),1,atol=1e-6)


def test_depth_path_camera_and_scale():
    p,z,a,rgb,K=scene(); K[0,1]=4; K[0,2]+=3; K[1,2]-=2
    d=build_depth(z,a,rgb,a>0,K,1); q=d['means']@K.T
    np.testing.assert_allclose(q[:,:2]/q[:,2:],d['uv'],atol=5e-6)
    b=build_depth(3*z,a,rgb,a>0,K,1)
    np.testing.assert_array_equal(b['uv'],d['uv']); np.testing.assert_allclose(b['means'],3*d['means'],rtol=2e-6,atol=1e-7)
    np.testing.assert_allclose(b['scales'],3*d['scales'],rtol=3e-4,atol=1e-7)


def test_mask_discontinuity_and_support():
    p,z,a,rgb,K=scene(); p[:,16:]*=2; p[3,3]=np.nan; a[5:9,5:9]=.5
    support=np.ones(z.shape,bool); support[11:14,3:7]=False
    d=build_xyz(p,a,rgb,support,1,K=K); x,y=d['uv'].T
    assert (a[y,x]>.8).all() and support[y,x].all(); assert np.isfinite(d['means']).all()
    n=np.array([-.2,0,1]); n/=np.linalg.norm(n)
    assert np.min(np.abs(d['normal']@n))>.9999
    assert np.all(d['scales'][:,0]<=2*d['means'][:,2]/160+1e-7)


def test_reject_bad_inputs():
    p,z,a,rgb,K=scene()
    for kw in ({'stride':0},{'stride':1,'max_points':2},{'K':np.zeros((3,3))}):
        with pytest.raises(ValueError):build_xyz(p,a,rgb,a>0,**kw)
    with pytest.raises(ValueError):build_xyz(p,a*2,rgb,a>0)
    with pytest.raises(ValueError):build_xyz(p,a,rgb,a)
    with pytest.raises(ValueError):build_xyz(p,a,rgb,np.zeros(z.shape,bool))
    with pytest.raises(ValueError):build_depth(-z,a,rgb,a>0,K)


def test_independent_ply_export_and_sealed_inputs(tmp_path):
    import json
    from PIL import Image
    from metric_integrity import digest
    from qualify_native_surfaces import run
    from ply_audit import read_vertices,columns
    p,z,a,rgb,K=scene(); p[...,0]+=.08
    ctx=tmp_path/'context';ctx.mkdir(); image=ctx/'rgb.png';Image.fromarray(rgb).save(image); ih=digest(image)
    context=ctx/'context.json';context.write_text(json.dumps(dict(schema='sharp2.hd_context/1',status='diagnostic_only',rgb_sha256=ih,target_hw=list(z.shape),native_hw=list(z.shape),reference_K=K.tolist(),native_K=K.tolist(),job=str(tmp_path/'missing_sharp_job'))));ch=digest(context)
    raw=ctx/'points.npz';np.savez(raw,points=p,alpha=a,axes=np.eye(3),rgb_to_map=[[1,0,0],[0,1,0]],image_sha256=ih,mask_sha256='a'*64,model_id='synthetic',model_revision='b'*40,convention='sapiens2_hf_xyz_explicit',pointmap_stage='metric_postprocessed')
    pr=tmp_path/'point'/'batch-report.json';pr.parent.mkdir(); pr.write_text(json.dumps(dict(schema='sharp2.9e.pointmap_batch/1',model='synthetic',revision='b'*40,precision='fp32',axes_hypothesis=np.eye(3).tolist(),cases={'x':dict(context=str(ctx),context_sha256=ch,artifact=str(raw),artifact_sha256=digest(raw),mask_sha256='a'*64,returncode=0)})))
    dep=tmp_path/'dp'/'case'/'evidence.npz';dep.parent.mkdir(parents=True);np.savez(dep,depth=z,reference_intrinsics=K,representation='camera_z_m',image_sha256=ih,context_sha256=ch)
    evidence=dict(schema='sharp2.hd_evidence/1',mode='dp2',model='synthetic-dp2',artifact_sha256=digest(dep),context_sha256=ch,rgb_sha256=ih,target_hw=list(z.shape));(dep.parent/'report.json').write_text(json.dumps(evidence))
    dr=dep.parent.parent/'batch-report.json';dr.write_text(json.dumps(dict(schema='sharp2.9e.evidence_batch/1',stage='dp2',execute=True,cases={'x':dict(context=str(ctx),artifact=str(dep),artifact_sha256=digest(dep),status='evidence_ready',returncode=0,report=evidence)})))
    output=tmp_path/'solo'; r=run('x',output,point_report=pr,stride=1);assert r['status']=='diagnostic_complete' and not r['F_ready']; assert list(r['variants'])==['sapiens_native']
    v,_=read_vertices(output/'sapiens_native'/'surface.ply',mmap=False);samples=np.load(output/'sapiens_native'/'samples.npz');x,y=samples['uv'].T;np.testing.assert_array_equal(columns(v,['x','y','z']),p[y,x])
    r=run('x',tmp_path/'dp-alone',dp2_report=dr,scene=True,stride=1);assert list(r['variants'])==['dp2_native']
    r=run('x',tmp_path/'paired',point_report=pr,dp2_report=dr,stride=1);assert r['common_uv_rows']>0 and len(r['variants'])==4
    assert r['variants']['sapiens_native_matched']['gaussians']==r['variants']['dp2_native_matched']['gaussians']
    # Exercise the new opt-in audit/export end to end on actual sealed PLYs.
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location('compare_native',Path(__file__).resolve().parents[2]/'tools/9e/compare_native_surfaces.py')
    comparison=importlib.util.module_from_spec(spec);spec.loader.exec_module(comparison)
    audited=comparison.run(tmp_path/'paired'/'report.json',tmp_path/'audit',refine_normals=True)
    assert audited['status']=='diagnostic_complete' and not audited['F_ready']
    for name in ('sapiens_native','dp2_native'):
        before,_=read_vertices(tmp_path/'paired'/name/'surface.ply',mmap=False)
        after,_=read_vertices(tmp_path/'audit'/(name+'_robust')/'surface.ply',mmap=False)
        for field in before.dtype.names:
            if not field.startswith('rot_'):np.testing.assert_array_equal(before[field],after[field])
        assert audited['variants'][name+'_robust']['refinement']['centers_unchanged']
    with pytest.raises(ValueError,match='fresh output'):run('x',output,point_report=pr)
    with raw.open('ab') as f:f.write(b'tamper')
    with pytest.raises(ValueError,match='artifact changed'):run('x',tmp_path/'bad',point_report=pr)

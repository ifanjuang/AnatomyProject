import json
import numpy as np
import pytest
from hd_context import prepare,load
from metric_integrity import digest
from test_hd_anatomy import fixture
from prepare_9e_binding import pack_observation,prepare_rdf,create_manifest


def context(tmp_path):
    job,*_=fixture(tmp_path);ctx=tmp_path/'hd';prepare(job,ctx,0);r,image,K=load(ctx);return job,ctx,r,image,K


def evidence(tmp_path,ctx,r,image,K):
    h=digest(image);ch=digest(ctx/'context.json');hw=tuple(r['target_hw']);out={}
    for mode,arrays in [('dp2',dict(depth=np.full(hw,2.,np.float32),reference_intrinsics=K,representation='camera_z_m')),('normals',dict(normals=np.tile([0.,0.,-1.],(*hw,1)).astype(np.float32),normal_convention='camera_xyz_aligned',reference_intrinsics=K)),('mask',dict(alpha=np.ones(hw,np.float32)))]:
        p=tmp_path/mode;p.mkdir();f=p/'evidence.npz';np.savez(f,image_sha256=h,context_sha256=ch,**arrays)
        (p/'report.json').write_text(json.dumps(dict(schema='sharp2.hd_evidence/1',mode=mode,target_hw=list(hw),rgb_sha256=h,context_sha256=ch,artifact_sha256=digest(f))))
        out[mode]=p
    folder=tmp_path/'regions';folder.mkdir();regions=folder/'regions.npz';np.savez(regions,image_sha256=h,K=K,region=np.ones(hw,np.int32),allowed=np.ones(hw,bool),region_namespace='test-template')
    return out,regions


def rdf_artifacts(tmp_path,r,image,K):
    h=digest(image);v=np.array([[0,0,2.],[0,1,2.],[1,0,2.]]);f=np.array([[0,1,2]]);uv=(v@K.T)[:,:2]/v[:,2:];rdf=tmp_path/'rdf';rdf.mkdir()
    native=rdf/'native_mesh.npz';np.savez(native,vertices=v,faces=f,canonical_identity_vertices=v,world_to_camera=np.eye(4),K=K,native_pixels=uv,native_visible=np.ones(3,bool),source_rgb_sha256=h,image_hw=r['target_hw'],report_json=json.dumps({'schema':'sharp2.rdf_native/1','resources':{'flame_assets':'a'*64}}))
    params=rdf/'native_parameters.npz';np.savez(params,x=[0.]);(rdf/'complete.json').write_text(json.dumps({p.name:digest(p) for p in (native,params)}))
    folder=tmp_path/'template';folder.mkdir();template=folder/'template.npz';np.savez(template,flame_assets_sha256='a'*64,faces=f,corner_uv=v[f][:,:,:2],face_region=np.ones(1,int),face_allowed=np.ones(1,bool),region_namespace='test-template')
    return rdf,template


def test_adapters_sealed_roundtrip(tmp_path):
    job,ctx,r,image,K=context(tmp_path);e,regions=evidence(tmp_path,ctx,r,image,K);rdf,template=rdf_artifacts(tmp_path,r,image,K)
    obs=tmp_path/'obs';report=pack_observation(ctx,e['dp2'],e['normals'],e['mask'],regions,obs);assert report['allowed_pixels']==np.prod(r['target_hw'])
    mesh=tmp_path/'mesh';rr=prepare_rdf(ctx,rdf,template,mesh,scale=1.5,alignment_note='fixture explicit scale');assert not rr['independent_scale_validated']
    with np.load(mesh/'mesh.npz') as a:np.testing.assert_allclose(a['vertices_camera'][:,2],3.)
    p=tmp_path/'manifest.json';s=create_manifest(ctx,obs/'observation.npz',mesh/'mesh.npz',p,geometry='native',depth_tol=.02,alignment='fixture',units='test units');assert s['region_namespace']=='test-template' and s['files']['ply']['sha256']==digest(job/'native_reference'/'000000.ply')


def test_adapters_fail_closed(tmp_path):
    _,ctx,r,image,K=context(tmp_path);e,regions=evidence(tmp_path,ctx,r,image,K);rdf,template=rdf_artifacts(tmp_path,r,image,K)
    (e['dp2']/'evidence.npz').write_bytes(b'changed')
    with pytest.raises(ValueError,match='seal'):pack_observation(ctx,e['dp2'],e['normals'],e['mask'],regions,tmp_path/'obs')
    with np.load(template) as a:d={k:a[k] for k in a.files}
    d['flame_assets_sha256']='b'*64;np.savez(template,**d)
    with pytest.raises(ValueError,match='digest mismatch'):prepare_rdf(ctx,rdf,template,tmp_path/'mesh',scale=1.,alignment_note='fixture')


def test_sapiens_sealed_variant(tmp_path):
    _,ctx,r,image,K=context(tmp_path);e,regions=evidence(tmp_path,ctx,r,image,K);root=tmp_path/'anatomy';variant=root/'normal_gated';variant.mkdir(parents=True);hw=tuple(r['target_hw']);h=digest(image);ch=digest(ctx/'context.json')
    maps=variant/'maps.npz';np.savez(maps,image_sha256=h,K=K,sapiens=np.full(hw,2.1),hybrid=np.full(hw,2.2),alpha=np.ones(hw))
    (variant/'report.json').write_text(json.dumps(dict(maps_sha256=digest(maps),relative_scale_applied=True,normal_gate='candidate_corroborated')))
    (root/'report.json').write_text(json.dumps(dict(schema='sharp2.hd_anatomy_qualification/1',status='diagnostic_complete',input_sha256=dict(context=ch,image=h,dp2=digest(e['dp2']/'evidence.npz'),normals=digest(e['normals']/'evidence.npz')),variants={'normal_gated':{}})))
    out=tmp_path/'obs';pack_observation(ctx,e['dp2'],e['normals'],e['mask'],regions,out,anatomy_variant=variant,depth_mode='hybrid')
    with np.load(out/'observation.npz') as d:np.testing.assert_allclose(d['depth'],2.2)
    (variant/'report.json').write_text(json.dumps(dict(maps_sha256=digest(maps),relative_scale_applied=False,normal_gate='candidate_corroborated')))
    with pytest.raises(ValueError,match='scale not aligned'):pack_observation(ctx,e['dp2'],e['normals'],e['mask'],regions,tmp_path/'rejected',anatomy_variant=variant,depth_mode='sapiens')


def test_scale_report_disjoint_tiles(tmp_path):
    from prepare_9e_binding import scale_candidate
    K=np.array([[80.,0,50],[0,80,50],[0,0,1.]]);v=np.array([[-1,-1,2.],[-1,1,2.],[1,-1,2.],[1,1,2.]])
    mesh=tmp_path/'mesh.npz';obs=tmp_path/'obs.npz';f=np.array([[0,1,2],[2,1,3]])
    np.savez(mesh,K=K,image_sha256='a'*64,region_namespace='x',vertices_camera=v,faces_camera=f)
    z=np.full((101,101),3.,np.float32);np.savez(obs,K=K,image_sha256='a'*64,region_namespace='x',depth=z,core=np.ones_like(z,bool),region=np.ones_like(z,int))
    r=scale_candidate(obs,mesh,tmp_path/'scale.json');assert r['additional_uniform_scale']==pytest.approx(1.5);assert r['heldout_spatial_tiles']['p95_abs_log']<1e-6 and r['metric_validated'] is False

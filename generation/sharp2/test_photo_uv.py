import numpy as np
import pytest
from camera_contract import intrinsics
from direct_anatomy import build
from subject_density_guard import SubjectGuard
from photo_uv import mappings,project,strict_sample,native_support,sample_photo,normal_local
from photo_uv_reference import render


def scene(tilt=.25):
    h,w=32,40;K=intrinsics(70,(h,w));y,x=np.indices((h,w));z=(2/(1-tilt*(x-K[0,2])/70)).astype(np.float32)
    core=(x>=3)&(x<w-3)&(y>=3)&(y<h-3);a=core.astype(np.float32)
    Y,X=np.indices((2*h,2*w));rgb=np.stack((50+180*(X%4<2),50+180*(Y%4<2),50+180*((X+Y)%4<2)),-1).astype(np.uint8)
    from PIL import Image
    grid=np.asarray(Image.fromarray(rgb).resize((w,h),Image.Resampling.LANCZOS))
    d,_=build(z,a,grid,K,stride=3,support=core);keep=SubjectGuard(a).safe(d,K);d={k:v[keep] for k,v in d.items()}
    m=mappings(d,K,z.shape,rgb.shape[:2]);ns=native_support(z,core,m['grid_from_photo'],rgb.shape[:2])
    return d,m,rgb,ns,z,core,K


def test_exact_uv_and_jacobian():
    d,m,rgb,_,z,_,K=scene();wh=np.array(rgb.shape[:2][::-1]);p=d['means'];D=m['tangent_sigma_world'];A=m['grid_from_photo']
    np.testing.assert_allclose(m['uv_center']*wh-.5,project(p,m['photo_K']),atol=1e-10)
    np.testing.assert_allclose(project(p,m['photo_K'])@A[:2,:2].T+A[:2,2],d['uv'],atol=2e-6)
    for i in range(2):
        delta=(project(p+D[:,:,i]*1e-4,m['photo_K'])-project(p-D[:,:,i]*1e-4,m['photo_K']))/2e-4/wh
        np.testing.assert_allclose(m['uv_jacobian'][:,:,i],delta,atol=1e-9)
    np.testing.assert_allclose(np.linalg.det(m['frame']),1,atol=1e-7)
    np.testing.assert_allclose(m['frame'][:,:,2],d['normal'],atol=1e-6)


def test_projective_vs_affine():
    d,m,*_=scene(0);assert m['affine_probe_error_px'].max()<1e-6
    d,m,rgb,ns,z,core,K=scene(.6);assert m['affine_probe_error_px'].max()>.01
    for k in ('uv_center','uv_jacobian','affine_probe_error_px'):
        scale={**d,'means':d['means']*2,'scales':d['scales']*2};mm=mappings(scale,K,z.shape,rgb.shape[:2])
        np.testing.assert_allclose(mm[k],m[k],atol=1e-7)


def test_strict_mask_and_depth_step():
    z=np.array([[2.,2.,4.],[2.,2.,4.]]);mask=np.ones_like(z,bool);mask[0,0]=False
    q=np.array([[1.,0.],[.5,0.],[1.5,.5],[-.1,0.],[2.,1.]])
    v,ok=strict_sample(z,mask,q,inverse_depth=True)
    np.testing.assert_array_equal(ok,[True,False,False,False,True]);np.testing.assert_array_equal(v,[2,0,0,0,4])
    assert strict_sample(z,mask,np.array([1.,0.]))[1]


def test_texture_no_hidden_or_background_read():
    d,m,rgb,ns,z,core,K=scene();p=d['means'][0];st=np.zeros((1,2));p=np.array([p])
    a=sample_photo(p,st,m,0,rgb,ns,z,core);assert a['valid'][0]
    b=sample_photo(p*2,st,m,0,rgb,ns,z,core);assert not b['valid'][0]
    c=sample_photo(p,st,m,0,rgb,np.zeros_like(ns),z,core);assert not c['valid'][0]


def test_normal_frame_and_rejection():
    d,m,*_=scene();R=m['frame'][0];n=np.array([.2,.3,np.sqrt(.87)]);out,ok=normal_local(np.array([R@n,-R@n,R[:,0],[np.nan,0,0]]),R)
    np.testing.assert_array_equal(ok,[True,True,False,False]);np.testing.assert_allclose(out[:2],np.tile(n,(2,1)),atol=1e-7)
    np.testing.assert_array_equal(out[2:],[[0,0,1],[0,0,1]])


def test_texture_render_same_geometry_and_alpha():
    d,m,rgb,ns,z,core,K=scene();r,s=render(d,m,rgb,ns,z,core,m['photo_K'],rgb.shape[:2]);
    assert s['exact_texture_samples']>0
    safe=(r['alpha']>.9)&ns
    assert safe.any()
    err=lambda a:np.mean((a[safe].astype(float)-rgb[safe])**2)
    assert err(r['exact'])<err(r['flat'])*.2
    assert np.max(r['alpha'][~ns])<=1/255
    with pytest.raises(ValueError,match='budget'):render(d,m,rgb,ns,z,core,K,z.shape,max_pairs=1)


def test_export_from_sealed_context(tmp_path):
    from test_hd_anatomy import fixture
    from hd_context import prepare,load
    from metric_integrity import digest
    from qualify_photo_uv import run
    job,_,_,_=fixture(tmp_path);ctx=tmp_path/'hd';prepare(job,ctx,0);r,image,K=load(ctx);h,w=r['target_hw']; y,x=np.indices((h,w));z=np.full((h,w),2,np.float32)
    a=((x>=2)&(x<w-2)&(y>=2)&(y<h-2)).astype(np.float32);mask=tmp_path/'mask.npz';raw=tmp_path/'raw.npz'
    np.savez(mask,alpha=a,image_sha256=digest(image),context_sha256=digest(ctx/'context.json'))
    pts=np.stack(((x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z),-1).astype(np.float32)
    np.savez(raw,points=pts,alpha=a,rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=1.,model_id='synthetic',model_revision='synthetic',image_sha256=digest(image),mask_sha256=digest(mask),raw_inference_hw=[h,w])
    n=np.zeros((h,w,3),np.float32);n[:,:,2]=1;normals=tmp_path/'normals.npz';np.savez(normals,normals=n,alpha=a,normal_convention='camera_xyz_aligned',image_sha256=digest(image),context_sha256=digest(ctx/'context.json'),reference_intrinsics=K)
    out=tmp_path/'uv';report=run(ctx,raw,mask,out,stride=1,normals=normals)
    assert report['status']=='diagnostic_complete' and report['background_gaussians_added']==0
    assert report['files']['photo.png']==report['input_sha256']['native_rgb']
    with np.load(out/'photo_uv.npz') as d:assert len(d['uv_center'])==report['stats']['gaussians']
    with np.load(out/'support.npz') as d:assert 'normals_camera' in d
    dp=tmp_path/'dp2.npz'
    fields=dict(depth=z,focal_px=K[0,0],reference_intrinsics=K,representation='camera_z_m',image_sha256=digest(image),context_sha256=digest(ctx/'context.json'))
    np.savez(dp,**fields)
    with pytest.raises(ValueError,match='requires aligned normals'):run(ctx,raw,mask,tmp_path/'missing_normals',dp2=dp)
    fused=run(ctx,raw,mask,tmp_path/'fused',stride=1,normals=normals,dp2=dp)
    assert fused['status']=='diagnostic_complete' and fused['geometry_fusion']['subject_only']
    assert fused['geometry_fusion']['changed_pixels']==0 and fused['files']['photo.png']==report['files']['photo.png']
    fields['reference_intrinsics']=K*2;np.savez(dp,**fields)
    with pytest.raises(ValueError,match='camera/RGB contract mismatch'):run(ctx,raw,mask,tmp_path/'wrong_dp',normals=normals,dp2=dp)
    with open(mask,'ab') as f:f.write(b'tampered')
    with pytest.raises(ValueError,match='same subject mask'):run(ctx,raw,mask,tmp_path/'bad')

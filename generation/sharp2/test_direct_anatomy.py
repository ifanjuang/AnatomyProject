import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from camera_contract import intrinsics,projection_jacobian
from direct_anatomy import build,export
from ply_audit import read_vertices,columns


def scene(h=32,w=40):
    y,x=np.indices((h,w));K=intrinsics(60,(h,w));z=(2/(1-.3*(x-K[0,2])/60)).astype(np.float32)
    rgb=np.stack((x*5,y*7,((x+y)%2)*255),-1).astype(np.uint8)
    return z,np.ones_like(z),rgb,K


def test_exact_projection_and_color(tmp_path):
    z,a,rgb,K=scene();d,r=build(z,a,rgb,K)
    uv=(d['means']@K.T);uv=uv[:,:2]/uv[:,2:];np.testing.assert_allclose(uv,d['uv'],atol=2e-6)
    assert r['gaussians']==z.size
    path=tmp_path/'direct.ply';export(path,d);v,_=read_vertices(path,mmap=False)
    np.testing.assert_array_equal(np.rint((columns(v,['f_dc_0','f_dc_1','f_dc_2'])*.28209479177387814+.5)*255).astype(np.uint8),rgb[d['uv'][:,1],d['uv'][:,0]])


def test_surface_orientation_and_footprint():
    z,a,rgb,K=scene();d,_=build(z,a,rgb,K)
    R=Rotation.from_quat(d['quats'][:,[1,2,3,0]]).as_matrix();n=np.array([-.3,0,1]);n/=np.linalg.norm(n)
    assert np.min(np.abs(R[:,:,2]@n))>.99999
    J=projection_jacobian(d['means'],K);M=J@(R[:,:,:2]*d['scales'][:,None,:2]);cov=M@M.transpose(0,2,1)
    np.testing.assert_allclose(cov,np.broadcast_to(np.eye(2)*.65**2,cov.shape),atol=1e-6)
    assert np.all(d['scales'][:,2]<d['scales'][:,1])


def test_discontinuities_mask_and_normals():
    z,a,rgb,K=scene();z[:,20:]*=2;a[6:9,6:9]=0
    ext=np.broadcast_to(np.array([1.,0,0]),(*z.shape,3));d,r=build(z,a,rgb,K,normals=ext)
    assert r['external_normals_corroborated_before_grazing_gate']==0
    assert (a[d['uv'][:,1],d['uv'][:,0]]>.8).all()
    assert np.min(np.abs(d['normal']@np.array([-.3,0,1])/np.sqrt(1.09)))>.99999
    ext=np.broadcast_to(np.array([-.3,0,1])/np.sqrt(1.09),(*z.shape,3));_,r=build(z,a,rgb,K,normals=ext);assert r['external_normals_corroborated_before_grazing_gate']>100


def test_common_support_and_scale():
    z,a,rgb,K=scene();mask=np.zeros_like(a,dtype=bool);mask[5:25,5:25]=True
    d,_=build(z,a,rgb,K,support=mask,stride=2);b,_=build(z*3,a,rgb,K,support=mask,stride=2)
    np.testing.assert_array_equal(d['uv'],b['uv']);np.testing.assert_allclose(b['means'],3*d['means'],rtol=2e-6);np.testing.assert_allclose(b['scales'],3*d['scales'],rtol=2e-5)
    with pytest.raises(ValueError,match='budget'):build(z,a,rgb,K,max_points=2)


def test_cpu_render(tmp_path):
    from direct_anatomy_render import render_views
    from reference_raster import ReferenceRaster
    z,a,rgb,K=scene(16,20);d,_=build(z,a,rgb,K)
    r=render_views(d,K,z.shape,tmp_path,backend=ReferenceRaster(),angles=(0,30))
    assert r['views'][0]['alpha_gt_90_pixels']>200 and (tmp_path/'yaw_+30_rgb.png').is_file()


def test_qualification(tmp_path):
    from test_hd_anatomy import fixture
    from hd_context import prepare,load
    from metric_integrity import digest
    from qualify_hd_anatomy import run as compare
    from qualify_direct_anatomy import run
    job,_,_,_=fixture(tmp_path);ctx=tmp_path/'hd';prepare(job,ctx,0);r,image,K=load(ctx);h,w=r['target_hw']; y,x=np.indices((h,w));z=(2+.001*x).astype(np.float32)
    pts=np.stack(((x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z),-1).astype(np.float32)
    raw=tmp_path/'raw.npz';dp=tmp_path/'dp.npz'
    np.savez(raw,points=pts,alpha=np.ones_like(z),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=1.,model_id='synthetic',model_revision='synthetic',image_sha256=digest(image),raw_inference_hw=[h,w])
    first=run(ctx,raw,tmp_path/'sapiens');assert first['status']=='diagnostic_complete' and list(first['variants'])==['sapiens_rgb']
    np.savez(dp,depth=z*1.1,focal_px=K[0,0],reference_intrinsics=K,representation='camera_z_m',image_sha256=digest(image),context_sha256=digest(ctx/'context.json'))
    q=tmp_path/'comparison';compare(ctx,dp,raw,q);maps=q/'unconstrained/maps.npz';out=run(ctx,raw,tmp_path/'direct',maps=maps)
    assert len(out['variants'])==5 and out['status']=='diagnostic_complete'
    with open(maps,'ab') as f:f.write(b'tampered')
    with pytest.raises(ValueError,match='provenance'):run(ctx,raw,tmp_path/'bad',maps=maps)

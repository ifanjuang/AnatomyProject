import json
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image
from camera_resolver import resolve_focal, frame_camera, require_temporal_camera
from engine import prepare_camera_frame, depth_signature
from metric_artifacts import record


def test_focal_priority_and_units():
    shape=(4000,6000)
    assert resolve_focal(shape)==(None,'dp2_estimated')
    assert resolve_focal(shape,metadata=4200)==(4200,'metadata')
    assert resolve_focal(shape,50,'mm',36,4200)==(50*6000/36,'manual_mm')
    assert resolve_focal(shape,35,'mm35')[0]==pytest.approx(35*6000/36)
    assert resolve_focal(shape,90,'hfov')[0]==pytest.approx(3000)
    assert resolve_focal(shape,90,'vfov')[0]==pytest.approx(2000)
    assert resolve_focal(shape,1234,metadata=4200)==(1234,'manual_px')

@pytest.mark.parametrize('args',[(50,'mm',None),(50,'mm',0),(0,'hfov',None),(180,'hfov',None),(50,'px',36),(-5,'px',None),(float('nan'),'px',None)])
def test_invalid_focal(args):
    with pytest.raises(ValueError): resolve_focal((4000,6000),*args)


def test_grid_and_effective_projection():
    c=frame_camera((101,201),(50,100),300,'manual_px')
    K=np.array(c['native_intrinsics_assumed']); A=np.array(c['grid_transform']); transformed=np.array(c['grid_transformed_intrinsics'])
    np.testing.assert_allclose(A@K,transformed)
    assert c['effective_model_intrinsics'][1][1]==300
    assert c['relative_fy_difference']!=0
    assert c['intrinsics_status']=='centered_scalar_assumption'
    assert c['metric_scale_independent']


def test_preprocess_no_exif_and_manual():
    a=SimpleNamespace(focal=50,focal_unit='mm',sensor_width_mm=36,lens_mode='corrected',distortion='0,0,0,0,0',max_mp=.01)
    rgb=np.zeros((200,300,3),np.uint8)
    orig,processed,f,source=prepare_camera_frame(rgb,None,a)
    assert orig.shape==rgb.shape
    assert f==pytest.approx(50*processed.shape[1]/36)
    assert source=='manual_mm'
    a.focal=0; a.focal_unit='px'; a.sensor_width_mm=None
    assert prepare_camera_frame(rgb,None,a)[2:]==(None,'dp2_estimated')
    a.lens_mode='brown'
    with pytest.raises(ValueError,match='focal'): prepare_camera_frame(rgb,None,a)


def test_temporal():
    require_temporal_camera((10,20),None,(10,20),500)
    require_temporal_camera((10,20),500,(10,20),500)
    with pytest.raises(ValueError): require_temporal_camera((10,20),600,(10,20),500)
    with pytest.raises(ValueError): require_temporal_camera((10,20),500,(10,20),None)
    with pytest.raises(ValueError): require_temporal_camera((20,10),500,(10,20),500)


def test_cache_camera_inputs(tmp_path):
    p=tmp_path/'a.png'; p.touch()
    a=SimpleNamespace(input=str(p),start=0,end=None,step=1,focal=50,model='l',precision='auto',temporal='independent',window=16,overlap=4,max_mp=4,lens_mode='corrected',distortion='0,0,0,0,0')
    baseline=depth_signature(a)
    a.focal_unit='mm'; a.sensor_width_mm=36
    changed=depth_signature(a); assert changed!=baseline
    a.sensor_width_mm=24; assert depth_signature(a)!=changed


def test_metric_manifest_native_grid(tmp_path):
    (tmp_path/'cache').mkdir(); (tmp_path/'PLY').mkdir()
    Image.new('RGB',(4,3)).save(tmp_path/'cache/a.png'); (tmp_path/'PLY/a.ply').write_bytes(b'ply')
    meta=dict(frame=0,native_height=6,native_width=8,camera_context=frame_camera((6,8),(3,4),10,'manual_px'),splat_grid=dict(width=8,height=6,focal_px=20))
    row=record(tmp_path,0,'a',np.ones((3,4)),10,meta)
    assert row['splat_grid']['intrinsics'][0][0]==20
    assert row['intrinsics'][0][0]==10
    with pytest.raises(ValueError): record(tmp_path,0,'a',np.ones((3,4)),11,meta)


def test_pointmap_reprojection():
    from pointmap_validation import reprojection_report
    from camera_contract import intrinsics
    h,w=32,48; K=intrinsics(45,(h,w)); y,x=np.indices((h,w)); z=np.ones((h,w))*2
    points=np.stack([(x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z],axis=-1)
    alpha=np.ones((h,w)); t=np.array([[1,0,0],[0,1,0]])
    report=reprojection_report(points,alpha,(h,w),t,np.eye(3),K)
    assert report['accepted'] and report['p95_px']<1e-10
    assert reprojection_report(points*7,alpha,(h,w),t,np.eye(3),K)['accepted']  # scale is independent
    assert not reprojection_report(points,alpha,(h,w),t,np.eye(3),intrinsics(90,(h,w)))['accepted']
    assert not reprojection_report(points,alpha,(h,w),t,np.diag([1,1,-1]),K)['accepted']


def test_pointmap_prepare_guard(tmp_path):
    from sapiens_guidance import prepare
    from metric_integrity import digest
    from camera_contract import intrinsics
    im=tmp_path/'rgb.png';Image.new('RGB',(16,16)).save(im)
    raw=tmp_path/'raw.npz';out=tmp_path/'out.npz'
    y,x=np.indices((16,16));z=np.ones((16,16))*2
    K=intrinsics(20,(16,16));p=np.stack([(x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z],-1)
    np.savez(raw,points=p,alpha=np.ones((16,16)),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),metres_per_unit=1,convention='camera_xyz_explicit',image_sha256=digest(im))
    prepare(raw,im,out,reference_K=K)
    with np.load(out) as d:assert json.loads(str(d['reprojection_report'].item()))['accepted']
    before=out.read_bytes()
    with pytest.raises(ValueError,match='reprojection'):prepare(raw,im,out,reference_K=intrinsics(40,(16,16)))
    assert out.read_bytes()==before


def test_guidance_camera_binding(tmp_path):
    from sapiens_guidance import prepare
    from human_depth import load_guidance
    from metric_integrity import digest
    from camera_contract import intrinsics
    im=tmp_path/'rgb.png';Image.new('RGB',(16,16)).save(im)
    raw=tmp_path/'raw.npz';out=tmp_path/'out.npz'
    y,x=np.indices((16,16));z=np.ones((16,16))*2
    K=intrinsics(20,(16,16));p=np.stack([(x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z],-1)
    np.savez(raw,points=p,alpha=np.ones((16,16)),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),metres_per_unit=1,convention='camera_xyz_explicit',image_sha256=digest(im))
    prepare(raw,im,out,reference_K=K)
    _,r=load_guidance(out,im,z,20)
    assert r['projection_status']=='pointmap_reprojection_passed'
    with pytest.raises(ValueError,match='camera changed'):load_guidance(out,im,z,40)


def test_ignore_focal_metadata_preserves_orientation_and_cache(tmp_path):
    from engine import frames
    from camera import focal_metadata
    p=tmp_path/'portrait.jpg'; exif=Image.Exif(); exif[274]=6; exif[41989]=90
    Image.new('RGB',(40,30)).save(p,exif=exif)
    _,_,rgb,meta=next(frames(p)); assert rgb.shape[:2]==(40,30) and meta>0
    _,_,rgb2,meta2=next(frames(p,ignore_focal_metadata=True)); assert meta2 is None
    np.testing.assert_array_equal(rgb,rgb2)
    a=SimpleNamespace(input=str(p),start=0,end=None,step=1,focal=0,model='l',precision='auto',temporal='independent',window=16,overlap=4,max_mp=4,lens_mode='corrected',distortion='0,0,0,0,0')
    before=depth_signature(a); a.ignore_focal_metadata=True
    assert depth_signature(a)!=before
    assert prepare_camera_frame(rgb,meta,a)[2:]==(None,'dp2_estimated')
    a.focal=123
    assert prepare_camera_frame(rgb,meta,a)[2:]==(123,'manual_px')

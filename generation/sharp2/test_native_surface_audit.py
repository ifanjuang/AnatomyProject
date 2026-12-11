import importlib.util
from pathlib import Path
import numpy as np
import pytest
from direct_xyz import build_depth
from camera_contract import intrinsics
from direct_anatomy import export
from metric_integrity import digest

spec=importlib.util.spec_from_file_location('native_audit',Path(__file__).resolve().parents[2]/'tools/9e/compare_native_surfaces.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def scene():
    h,w=24,32; K=intrinsics(160,(h,w));z=np.full((h,w),2,np.float32)
    d=build_depth(z,np.ones_like(z),np.zeros((h,w,3),np.uint8),np.ones_like(z,bool),K,1)
    return d,K,(h,w)


def test_plane_metrics_and_scale():
    d,K,hw=scene();r=m.measures(d,K,hw,1)
    assert r['native_camera_reprojection_px']['p95']<1e-5
    assert r['axes']['x']['normal_chord_residual_over_spacing']['p95']<1e-5
    assert r['axes']['y']['continuous_normal_angle_deg']['p95']<.1
    other=dict(d,means=d['means']*3,scales=d['scales']*3)
    b=m.measures(other,K,hw,1)
    assert b['projected_major_sigma_px']['median']==pytest.approx(r['projected_major_sigma_px']['median'],rel=1e-5)


def test_exact_subset_and_tamper(tmp_path):
    d,K,hw=scene(); sub={k:v[::2].copy() for k,v in d.items()}
    m.subset_check(d,sub,hw)
    wrong=dict(sub,means=sub['means']+.01)
    with pytest.raises(ValueError,match='differs'):m.subset_check(d,wrong,hw)
    folder=tmp_path/'sample';folder.mkdir();ply=folder/'surface.ply';samples=folder/'samples.npz'
    export(ply,d);np.savez(samples,uv=d['uv'],normal=d['normal'])
    meta=dict(ply='sample/surface.ply',ply_sha256=digest(ply),samples_sha256=digest(samples),gaussians=len(d['uv']),color_encoding='sRGB_SH0',quaternion='WXYZ',scale_encoding='log',opacity_encoding='logit')
    dd,_=m.load_candidate(tmp_path,'sample',meta,hw,1);np.testing.assert_array_equal(dd['means'],d['means'])
    with samples.open('ab') as f:f.write(b'tamper')
    with pytest.raises(ValueError,match='seal mismatch'):m.load_candidate(tmp_path,'sample',meta,hw,1)


def test_registration_not_promoted():
    _,K,_=scene(); row=dict(status='diagnostic_complete',pointmap_sha256='p',dp2_sha256='d',K_unchanged=K.tolist(),translated=dict(dp2_relative_scale_fit_train=2,translation_xyz_model_units=[1,2,3],holdout_projection_compatible=False))
    a=dict(schema='sharp2.9e.pointmap_align_diagnostic/1',pointmap_report_sha256='pb',dp2_report_sha256='db',cases={'a':row})
    r=m.display_registration(a,'a','p','d','pb','db',K)
    assert r['offset']==[2,4,6] and not r['holdout_projection_compatible']
    with pytest.raises(ValueError):m.display_registration(a,'a','changed','d','pb','db',K)

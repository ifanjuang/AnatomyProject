import numpy as np
import pytest
from camera_contract import intrinsics
from native_photo_reference import native_surface,audit_rgb_samples


def scene():
    h,w=20,24; y,x=np.indices((h,w)); core=(x>=3)&(x<21)&(y>=3)&(y<17)
    z=np.full((h,w),2,np.float32);a=core.astype(np.float32);Y,X=np.indices((2*h,2*w));rgb=np.stack((X%2*255,Y%2*255,(X+Y)%2*255),axis=-1).astype(np.uint8)
    return z,a,core,rgb,intrinsics(40,(h,w)),intrinsics(80,(2*h,2*w))


def test_exact_native_rgb_and_subject_only():
    z,a,core,rgb,k,kn=scene();d,r=native_surface(z,a,core,rgb,k,kn,max_points=5000)
    x,y=d['uv'].T;assert r['interpolated_geometry'] and r['background_gaussians_added']==0
    assert r['exact_rgb_samples']==len(x) and len(x)>core.sum()
    assert np.unique(d['rgb'],axis=0).shape[0]==4
    np.testing.assert_array_equal(d['rgb'],rgb[y,x]);np.testing.assert_allclose(d['means'][:,2],2)
    assert ((x>=7)&(x<=40)&(y>=7)&(y<=32)).all()
    p=d['means']@kn.T;np.testing.assert_allclose(p[:,:2]/p[:,2:],d['uv'],atol=1e-5)
    # High-frequency native texture has no effect on reconstructed XYZ or scales.
    flat=np.full_like(rgb,128);dd,_=native_surface(z,a,core,flat,k,kn,max_points=5000)
    for key in ('means','scales','normal','uv','quats','opacities'):np.testing.assert_array_equal(d[key],dd[key])
    dd['rgb'][0]=0
    with pytest.raises(ValueError,match='differs'):audit_rgb_samples(dd,flat)


def test_budget_and_camera_fail_closed():
    z,a,core,rgb,k,kn=scene()
    with pytest.raises(ValueError,match='budget'):native_surface(z,a,core,rgb,k,kn,max_points=10)
    with pytest.raises(ValueError,match='camera mismatch'):native_surface(z,a,core,rgb,k,intrinsics(90,rgb.shape[:2]),max_points=5000)


def test_depth_step_not_interpolated():
    z,a,core,rgb,k,kn=scene();z[:,12:]=3
    d,r=native_surface(z,a,core,rgb,k,kn,max_points=5000)
    assert set(np.round(d['means'][:,2],4))=={2,3}
    assert not np.isin(d['uv'][:,0],[23,24]).any()

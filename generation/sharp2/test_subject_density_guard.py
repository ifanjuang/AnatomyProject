import numpy as np
import pytest
from direct_anatomy import build
from adaptive_direct import refine
from structure_direct import refine_structure
from subject_density_guard import SubjectGuard,load_guard,protect_raster
from camera_contract import intrinsics
from metric_integrity import digest


def scene():
    h,w=96,128; y,x=np.indices((h,w));z=np.full((h,w),2,np.float32);a=np.ones_like(z)
    rgb=np.stack([np.where(x%4<2,30,225),np.where(y%4<2,50,215),np.full_like(x,128)],-1).astype(np.uint8)
    mask=np.where(((x-64)/46)**2+((y-48)/36)**2<1,1.,0.).astype(np.float32)
    mask[40:45,60:65]=.5 # uncertain internal patch
    return z,a,rgb,intrinsics(100,(h,w)),mask

@pytest.mark.parametrize('method',[refine,refine_structure])
def test_frozen_background_and_uncertain_boundary(method):
    z,a,rgb,K,mask=scene();g=SubjectGuard(mask);b,_=build(z,a,rgb,K,stride=4)
    d,p,r=method(b,z,a,rgb,K,stride=4,subject_guard=g)
    assert r['replaced_parents']>0
    frozen=~g.safe(b,K); idx={tuple(uv):i for i,uv in enumerate(d['uv']) if p['level'][i]==0}
    for i in np.flatnonzero(frozen):
        j=idx[tuple(b['uv'][i])]
        for k in b:np.testing.assert_array_equal(b[k][i],d[k][j])
    kids=p['level']!=0;assert g.safe({k:v[kids] for k,v in d.items()},K).all()
    assert not np.any(mask[d['uv'][kids,1],d['uv'][kids,0]]<.99)
    assert not np.any((p['parent_uv'][kids]==[60,40]).all(1))


def test_only_background_texture_does_not_trigger():
    z,a,rgb,K,mask=scene();rgb[mask>=.99]=128
    b,_=build(z,a,rgb,K,stride=4)
    for f in (refine,refine_structure):
        d,p,r=f(b,z,a,rgb,K,stride=4,subject_guard=SubjectGuard(mask))
        assert r['replaced_parents']==0
        for k in b:np.testing.assert_array_equal(b[k],d[k])


def test_mask_required_and_bound(tmp_path):
    z,a,rgb,K,mask=scene(); path=tmp_path/'mask.npz';raw=tmp_path/'pointmap.npz'
    np.savez(path,alpha=mask,image_sha256='image',context_sha256='context')
    np.savez(raw,mask_sha256=digest(path))
    assert load_guard(path,raw,image_sha256='image',context_sha256='context',shape=z.shape).core.any()
    with pytest.raises(ValueError,match='provenance'):load_guard(path,raw,image_sha256='other',context_sha256='context',shape=z.shape)
    np.savez(raw,mask_sha256='wrong')
    with pytest.raises(ValueError,match='same subject mask'):load_guard(path,raw,image_sha256='image',context_sha256='context',shape=z.shape)
    with pytest.raises(ValueError,match='confident'):SubjectGuard(a)
    from qualify_direct_anatomy import run
    with pytest.raises(ValueError,match='subject-only'):run('missing','missing','missing',adaptive=True,stride=4)


def test_raster_rejects_background_spill(tmp_path):
    from PIL import Image
    z,a,rgb,K,mask=scene();g=SubjectGuard(mask);f=tmp_path/'b';c=tmp_path/'c';f.mkdir();c.mkdir()
    for folder in (f,c):
        Image.fromarray(rgb).save(folder/'rgb.png');Image.fromarray(np.full(z.shape,255,np.uint8)).save(folder/'a.png')
    v=dict(views=[dict(yaw=0,rgb='rgb.png',alpha='a.png')]);gate=dict(native_raster=True,status='diagnostic_gate_passed')
    assert protect_raster(gate,f,c,v,v,g)['subject_background']['status']=='passed'
    changed=rgb.copy();changed[0,0,0]+=3;Image.fromarray(changed).save(c/'rgb.png')
    assert protect_raster(gate,f,c,v,v,g)['status']=='diagnostic_gate_not_passed'
    assert gate['subject_background']['changed_pixels_above_one_code']==1

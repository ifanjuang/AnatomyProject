import numpy as np
import pytest
from observed_uv_bake import bake


def scene():
    n=64;K=np.array([[64.,0,31.5],[0,64.,31.5],[0,0,1.]])
    # Front-facing plane (outward normal -Z), exactly aligned with atlas texel centres.
    v=np.array([[-1,-1,2],[-1,1,2],[1,1,2],[1,-1,2.]])
    f=np.array([[0,1,2],[0,2,3]])
    uv=np.array([[0,1],[0,0],[1,0],[1,1.]])[f]
    y,x=np.indices((n,n));rgb=np.stack((x*4,y*4,(x+y)%2*255),-1).astype(np.uint8)
    z=np.full((n,n),2.);core=np.ones((n,n),bool)
    return v,f,uv,np.ones(2,bool),rgb,z,core,K


def test_exact_plane_and_shared_diagonal():
    s=scene();d,r=bake(*s,size=(64,64))
    assert r['observed']==4096 and r['ambiguous']==0
    assert np.array_equal(d['rgb'],s[4]);assert np.all(d['provenance']==1)
    assert np.allclose(d['source_px'][7,19],[19,7])


def test_mirror_and_udim():
    s=list(scene());s[2][...,0]=1-s[2][...,0];s[2]+=np.array([2,1])
    d,r=bake(*s,tile=(2,1),size=(64,64))
    assert r['tile']==1013;assert np.array_equal(d['rgb'],s[4][:,::-1])


def test_subject_mask_and_wrong_depth():
    s=list(scene());s[6][:,:16]=False;s[5][:,32:]=3.
    d,r=bake(*s,size=(64,64));assert r['observed']==1024
    assert np.all(d['rgb'][d['provenance']!=1]==0)
    assert np.all(d['provenance'][:,:16]==2)


def test_hidden_mesh_even_if_occluder_not_admitted():
    s=list(scene());s[0]=np.vstack((s[0],s[0]*.5));s[1]=np.vstack((s[1],s[1]+4));s[2]=np.concatenate((s[2],s[2]+[1,0]));s[3]=np.array([True,True,False,False])
    d,r=bake(*s,size=(32,32));assert r['observed']==0 and r['unknown']==1024


def test_overlapping_charts_not_resolved_by_face_order():
    s=list(scene());s[0]=np.vstack((s[0],s[0]*1.2));s[1]=np.vstack((s[1],s[1]+4));s[2]=np.concatenate((s[2],s[2]));s[3]=np.ones(4,bool)
    d,r=bake(*s,size=(32,32));assert r['ambiguous']==1024 and r['observed']==0


def test_backface_and_unadmitted():
    s=list(scene());s[1]=s[1][:,::-1];s[2]=s[2][:,::-1];s[3][0]=False
    d,r=bake(*s,size=(32,32));assert r['observed']==0;assert r['rejected']['backface_or_grazing']>0


def test_budget_crossing_and_invalid():
    s=list(scene());
    with pytest.raises(ValueError,match='budget'):bake(*s,size=(64,64),max_work=20)
    s[2][0,0,0]=1.2
    with pytest.raises(ValueError,match='crosses'):bake(*s)


def test_linear_light_native_high_resolution():
    s=list(scene());s[4]=np.repeat(np.repeat(s[4],2,0),2,1)
    d,r=bake(*s,size=(128,128));assert r['observed']>15000
    # Interior native samples retain exact 2x nearest-expanded pattern.
    assert np.array_equal(d['rgb'][2:-2,2:-2],s[4][2:-2,2:-2])


def test_close_hidden_sheet_not_admitted_by_depth_tolerance():
    s=list(scene());s[0]=np.vstack((s[0],s[0]*.999));s[1]=np.vstack((s[1],s[1]+4));s[2]=np.concatenate((s[2],s[2]+[1,0]));s[3]=np.array([True,True,False,False])
    d,r=bake(*s,size=(32,32));assert r['observed']==0


def test_grazing_and_depth_cut():
    s=list(scene());s[5][:,32:]=2.05
    d,r=bake(*s,size=(128,128));assert r['unknown']>8192
    assert not np.any(d['provenance'][:,64:]==1)


def test_uv_subpixel_linear_light():
    s=list(scene());s[4][:]=0;s[4][:,1::2]=255
    d,r=bake(*s,size=(32,32));assert r['observed']==1024
    assert np.all(d['rgb']==188)


def test_cli_seal_and_output(tmp_path,monkeypatch):
    import json,sys
    from PIL import Image
    from metric_integrity import digest
    from observed_uv_bake import main
    v,f,uv,allow,rgb,z,core,K=scene();root=tmp_path/'source';root.mkdir()
    Image.fromarray(rgb).save(root/'photo.png');np.savez(root/'support.npz',depth=z,core=core)
    files={k:digest(root/k) for k in ('photo.png','support.npz')}
    (root/'report.json').write_text(json.dumps(dict(schema='sharp2.photo_uv/1',status='diagnostic_complete',geometry_K=K.tolist(),files=files)))
    mesh=tmp_path/'mesh.npz';np.savez(mesh,vertices=v,faces=f,corner_uv=uv,face_allowed=allow)
    dest=tmp_path/'atlas';monkeypatch.setattr(sys,'argv',['bake',str(root),str(mesh),'--output',str(dest),'--size','64']);main()
    assert np.array_equal(np.asarray(Image.open(dest/'observed_rgb.1001.png')),rgb)
    assert json.loads((dest/'report.json').read_text())['input_sha256']['photo.png']==files['photo.png']
    with (root/'photo.png').open('ab') as h:h.write(b'x')
    monkeypatch.setattr(sys,'argv',['bake',str(root),str(mesh),'--output',str(tmp_path/'bad')])
    with pytest.raises(ValueError,match='unsealed'):main()
    assert not (tmp_path/'bad').exists()


from observed_uv_bake import bake_mesh_only, signed_volume, is_closed_oriented


def box():
    """Closed box, outward winding ((b-a)x(c-a) points outward), in front of the camera."""
    v = np.array([[-1, -1, 2], [1, -1, 2], [1, 1, 2], [-1, 1, 2], [-1, -1, 4], [1, -1, 4], [1, 1, 4], [-1, 1, 4.]])
    f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [3, 6, 2], [3, 7, 6], [0, 4, 7], [0, 7, 3], [1, 2, 6], [1, 6, 5]])
    if signed_volume(v, f) < 0:
        f = f[:, [0, 2, 1]]
    return v, f


def test_closed_mesh_detection_and_signed_volume():
    v, f = box()
    assert is_closed_oriented(f) and abs(signed_volume(v, f) - 8.0) < 1e-9
    assert signed_volume(v, f[:, [0, 2, 1]]) == -signed_volume(v, f)
    assert is_closed_oriented(f[:, [0, 2, 1]])                    # consistently reversed is still closed
    assert not is_closed_oriented(f[:-1])                         # a hole
    g = f.copy(); g[0] = g[0][[0, 2, 1]]
    assert not is_closed_oriented(g)                              # one face with the wrong winding


def plane_scene():
    v = np.array([[-1, -1, 2], [-1, 1, 2], [1, 1, 2], [1, -1, 2.]]); f = np.array([[0, 1, 2], [0, 2, 3]])
    uv = np.array([[0, 1], [0, 0], [1, 0], [1, 1.]])[f]
    y, x = np.indices((64, 64)); rgb = np.stack((x * 4, y * 4, (x + y) % 2 * 255), -1).astype(np.uint8)
    K = np.array([[64., 0, 31.5], [0, 64., 31.5], [0, 0, 1.]])
    return v, f, uv, rgb, K


def test_mesh_only_open_mesh_needs_an_explicit_winding():
    v, f, uv, rgb, K = plane_scene()
    with pytest.raises(ValueError, match='explicit'):
        bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, size=(64, 64), grid_scale=1.0)
    d, r = bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, size=(64, 64), grid_scale=1.0, winding='outward')
    assert r['observed'] == 4096 and r['winding_flipped'] is False and r['winding_mode'] == 'outward'
    assert np.array_equal(d['rgb'], rgb)
    # the same plane declared inward is flipped together with its UVs and is then back-facing: nothing observed
    d2, r2 = bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, size=(64, 64), grid_scale=1.0, winding='inward')
    assert r2['winding_flipped'] is True and r2['observed'] == 0 and r2['rejected']['backface_or_grazing'] > 0


def test_mesh_only_reports_its_weaker_evidence():
    v, f, uv, rgb, K = plane_scene()
    _, r = bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, size=(64, 64), grid_scale=1.0, winding='outward')
    assert r['depth_source'] == 'mesh_envelope_only' and r['independent_depth'] is False and r['schema'].endswith('mesh_only/1')
    assert all(r[k] is False for k in ('independent_view_validated', 'anatomical_binding_qualified', 'geometry_published'))
    assert 'overshoots' in r['note']


def test_mesh_only_closed_box_hides_the_far_face_and_auto_winding_is_stable():
    v, f = box()
    # UV: each face gets its own small non-overlapping square cell in a 4x3 grid
    uv = np.zeros((len(f), 3, 2))
    for i in range(len(f) // 2):
        cx, cy = (i % 3) / 3, (i // 3) / 3
        q = np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) / 3 * .9 + [cx + .02, cy + .02]
        uv[2 * i] = q[[0, 1, 2]]; uv[2 * i + 1] = q[[0, 2, 3]]
    y, x = np.indices((96, 96)); rgb = np.stack((x * 2, y * 2, (x + y) % 2 * 255), -1).astype(np.uint8)
    K = np.array([[96., 0, 47.5], [0, 96., 47.5], [0, 0, 1.]])
    d, r = bake_mesh_only(v, f, uv, np.ones(len(f), bool), rgb, K, size=(96, 96), grid_scale=.5)
    assert r['winding_flipped'] is False and r['winding_mode'] == 'auto' and r['observed'] > 0
    # an inward-wound copy of the same box (faces and corners reversed) gives the identical bake
    d2, r2 = bake_mesh_only(v, f[:, [0, 2, 1]], uv[:, [0, 2, 1]], np.ones(len(f), bool), rgb, K, size=(96, 96), grid_scale=.5)
    assert r2['winding_flipped'] is True and r2['observed'] == r['observed'] and np.array_equal(d['rgb'], d2['rgb'])
    # the far face (faces 2,3 -> cells 1) lies fully behind the near one: never observed
    far = np.isin(d['face'], [2, 3])
    assert not (d['provenance'][far] == 1).any()
    # and the near face is observed
    assert (d['provenance'][np.isin(d['face'], [0, 1])] == 1).any()


def test_mesh_only_rejects_bad_inputs():
    v, f, uv, rgb, K = plane_scene()
    with pytest.raises(ValueError):
        bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, grid_scale=0, winding='outward')
    with pytest.raises(ValueError):
        bake_mesh_only(v, f, uv, np.ones(2, bool), np.zeros((4000, 4000, 3), np.uint8), K, grid_scale=1.0, winding='outward')
    with pytest.raises(ValueError, match='winding must'):
        bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, winding='maybe')
    behind = v.copy(); behind[:, 2] = -2
    with pytest.raises(ValueError):
        bake_mesh_only(behind, f, uv, np.ones(2, bool), rgb, K, size=(8, 8), winding='outward')


def test_mesh_only_default_grid_is_the_finest_within_budget():
    v, f, uv, rgb, K = plane_scene()
    _, r = bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, size=(64, 64), winding='outward')
    assert r['grid_hw'] == [64, 64]                                  # small photo: full resolution
    big = np.zeros((3000, 2000, 3), np.uint8); Kb = np.array([[3000., 0, 999.5], [0, 3000., 1499.5], [0, 0, 1.]])
    _, rb = bake_mesh_only(v, f, uv, np.ones(2, bool), big, Kb, size=(64, 64), winding='outward')
    assert rb['grid_hw'][0] * rb['grid_hw'][1] <= 1_100_000 and rb['grid_hw'][0] * rb['grid_hw'][1] > 1_000_000


def test_mesh_only_explicit_grid_scale_still_validated():
    v, f, uv, rgb, K = plane_scene()
    with pytest.raises(ValueError, match='grid'):
        bake_mesh_only(v, f, uv, np.ones(2, bool), rgb, K, grid_scale=1.5, winding='outward')


def test_smooth_vertex_normals_only_change_the_grazing_test():
    s=scene(); vn=np.tile([0,0,-1.],(4,1))
    d,r=bake(*s,size=(64,64),vertex_normals=vn); d0,r0=bake(*s,size=(64,64))
    assert np.array_equal(d['provenance'],d0['provenance']) and np.array_equal(d['rgb'],d0['rgb'])
    tilt=np.tile([0,0,1.],(4,1)); d1,r1=bake(*s,size=(64,64),vertex_normals=tilt)   # smooth normals facing away: flat face normal is overridden
    assert r1['observed']==0 and r1['rejected']['backface_or_grazing']==4096


def test_invalid_vertex_normals_refused():
    s=scene()
    for bad in (np.zeros((4,3)),np.ones((3,3)),np.full((4,3),np.nan)):
        try: bake(*s,size=(64,64),vertex_normals=bad)
        except ValueError: continue
        raise AssertionError('invalid vertex normals accepted')

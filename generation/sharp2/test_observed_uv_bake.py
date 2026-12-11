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

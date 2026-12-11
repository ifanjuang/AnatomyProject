import numpy as np
import pytest
from multiview_uv import accumulate
from observed_uv_bake import bake
from test_observed_uv_bake import scene


def two_views():
    a=list(scene()); b=list(scene())
    # Same canonical plane, different camera-space pose/translation and image.
    # Exact same projected coordinates with a uniform scale (scale ambiguity).
    b[0]=b[0]*1.3;b[5]=b[5]*1.3
    a[6][:,40:]=False;b[6][:,:24]=False
    # The second source has an actual color change in one channel.
    b[4]=b[4].copy();b[4][...,1]=np.minimum(b[4][...,1].astype(int)+12,255)
    return [bake(*s,size=(64,64))[0] for s in (a,b)]


def test_union_exact_primary_and_secondary():
    views=two_views();d,r=accumulate(views)
    a,b=views;o=a['provenance']==1; new=(b['provenance']==1)&~o
    assert r['observed']==4096 and r['additional_observed']==1536
    assert np.array_equal(d['rgb'][o],a['rgb'][o]);assert np.array_equal(d['rgb'][new],b['rgb'][new])
    assert np.all(d['source_view'][o]==0) and np.all(d['source_view'][new]==1)
    assert np.all(d['observation_count'][:,24:40]==2)


def test_conflicts_keep_primary_else_unknown():
    a,b=two_views();c={k:v.copy() for k,v in b.items()};c['rgb'][c['provenance']==1]=255-c['rgb'][c['provenance']==1]
    d,r=accumulate([a,b,c],max_rgb_difference=0)
    o=a['provenance']==1
    assert r['conflicts']>0 and r['unresolved_conflicts']>0
    assert np.array_equal(d['rgb'][o],a['rgb'][o]);assert not np.any(d['provenance'][:,40:]==1)


def test_no_average_and_incidence_rank():
    a,b=two_views();c={k:v.copy() for k,v in b.items()};o=c['provenance']==1
    c['rgb'][o]=np.minimum(c['rgb'][o].astype(int)+1,255); c['incidence'][o]=1
    b['incidence'][o]=.5
    d,_=accumulate([a,b,c]);assert np.all(d['source_view'][:,40:]==2)
    assert np.array_equal(d['rgb'][:,40:],c['rgb'][:,40:])


def test_ambiguity_fails_closed():
    a,b=two_views();b['provenance'][0,0]=3
    d,r=accumulate([a,b]);assert d['provenance'][0,0]==3 and d['source_view'][0,0]==-1
    assert r['primary_preserved']==r['primary_observed']-1


def test_reject_different_chart_and_invalid_data():
    a,b=two_views();b['face'][0,0]=42
    with pytest.raises(ValueError,match='ownership'):accumulate([a,b])
    b['face'][0,0]=a['face'][0,0];b['source_px'][0,30]=np.nan
    with pytest.raises(ValueError,match='support'):accumulate([a,b])


def test_one_view():
    a,_=two_views();d,r=accumulate([a]);assert np.array_equal(d['rgb'],a['rgb']);assert r['additional_observed']==0


def test_cli(tmp_path,monkeypatch):
    import json,sys
    from PIL import Image
    from metric_integrity import digest
    from observed_uv_bake import main as bake_main
    from multiview_uv import main
    args=[]
    for i in range(2):
        v,f,uv,allow,rgb,z,core,K=scene();root=tmp_path/f'source{i}';root.mkdir()
        core[:,:24]=False if i else True
        if i:rgb[...,0]=np.minimum(rgb[...,0].astype(int)+1,255)
        else:core[:,40:]=False
        Image.fromarray(rgb).save(root/'photo.png');np.savez(root/'support.npz',depth=z,core=core)
        files={k:digest(root/k) for k in ('photo.png','support.npz')}
        (root/'report.json').write_text(json.dumps(dict(schema='sharp2.photo_uv/1',status='diagnostic_complete',geometry_K=K.tolist(),files=files)))
        mesh=tmp_path/f'mesh{i}.npz';np.savez(mesh,vertices=v,faces=f,corner_uv=uv,face_allowed=allow)
        dest=tmp_path/f'atlas{i}';monkeypatch.setattr(sys,'argv',['bake',str(root),str(mesh),'--output',str(dest),'--size','64']);bake_main()
        args+=['--view',str(i),str(dest),str(mesh)]
    out=tmp_path/'merged';base=['merge',*args,'--primary','0','--subject-id','synthetic','--appearance-id','same']
    monkeypatch.setattr(sys,'argv',base+['--output',str(out)]);main()
    r=json.loads((out/'report.json').read_text());assert r['observed']==4096 and len(r['source_views'])==2
    with (tmp_path/'atlas1'/'observed_rgb.1001.png').open('ab') as h:h.write(b'x')
    monkeypatch.setattr(sys,'argv',base+['--output',str(tmp_path/'bad')]);
    with pytest.raises(ValueError,match='unsealed'):main()
    assert not (tmp_path/'bad').exists()


def test_rotated_pose_same_canonical_texture():
    a=list(scene()); b=list(scene()); reference=a[4].copy()
    a[6][:,40:]=False;b[6][:,:24]=False
    # Rigid 90-degree rotation about optical axis: geometry, pixels and
    # masks transform consistently, canonical face-corner UVs do not.
    b[0]=b[0]@np.array([[0,1,0],[-1,0,0],[0,0,1.]])
    b[4]=np.rot90(b[4],-1).copy();b[6]=np.rot90(b[6],-1).copy()
    views=[bake(*s,size=(64,64))[0] for s in (a,b)]
    d,r=accumulate(views)
    assert r['observed']==4096 and r['conflicts']==0
    assert np.array_equal(d['rgb'],reference)

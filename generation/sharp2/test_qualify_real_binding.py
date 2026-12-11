import json
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from canonical_ply import write
from metric_integrity import digest
from ply_audit import REQUIRED
from qualify_real_binding import build, run_binding, inventory, select_rows, footprint_ok


def fixture(root,bend=0.):
    root.mkdir();image=root/'grid.png';Image.new('RGB',(101,101)).save(image);h=digest(image)
    K=np.array([[100.,0,20],[0,100,20],[0,0,1.]])
    v=np.array([[0,0,2.],[0,1,2.],[1,0,2.],[1,1,2.+bend]])
    f=np.array([[0,1,2],[2,1,3]])
    m=np.array([[.48,.48,2.],[.2,.2,2.],[0.,0.,1.],[.02,.02,2.]])
    a=np.zeros(len(m),dtype=[(k,'<f4') for k in REQUIRED]);a['rot_0']=1
    for i,k in enumerate(('x','y','z')):a[k]=m[:,i]
    for i in range(3):a[f'scale_{i}']=np.log(.035)
    ply=root/'source.ply';write(ply,a)
    z=np.full((101,101),2.,dtype=np.float32);region=np.ones(z.shape,np.int32);core=np.ones(z.shape,bool)
    # Row 3 close to a semantic/support boundary; center valid but footprint fails.
    core[:19]=False;core[:,:19]=False
    normals=np.zeros((*z.shape,3),np.float32);normals[:,:,2]=-1
    obs=root/'obs.npz';np.savez(obs,image_sha256=h,K=K,region_namespace='fixture',depth=z,region=region,core=core,normals_camera=normals)
    mesh=root/'mesh.npz';R=np.array([[0.,0,1],[0,1,0],[-1,0,0]])
    np.savez(mesh,image_sha256=h,K=K,region_namespace='fixture',vertices_camera=v,faces_camera=f,face_region=np.ones(2,int),face_allowed=np.ones(2,bool),canonical_vertices=v@R.T+[0,0,3],canonical_faces=f,canonical_corner_uv=v[f][:,:,:2])
    spec=dict(schema='sharp2.9e.real_binding/1',coordinate_frame='x_right_y_down_z_forward',pixel_centers='integer',region_namespace='fixture',absolute_depth_tol=.02,provenance={k:'synthetic test' for k in ('alignment','control_points','semantic_regions','source_geometry','units')},files={k:{'path':p.name,'sha256':digest(p)} for k,p in dict(image=image,ply=ply,observation=obs,mesh=mesh).items()})
    p=root/'manifest.json';p.write_text(json.dumps(spec));return p


@pytest.mark.parametrize('bend,expected',[(0.,[2,1,2,2]),(.002,[2,1,1,2]),(.25,[2,1,1,1])])
def test_actual_binding_four_modes(tmp_path,bend,expected):
    p=fixture(tmp_path/'input',bend);a,rows,r=build(p)
    assert rows.tolist()==[0,1,3];assert a['point_allowed'].tolist()==[True,True,False]
    o=tmp_path/'out';r=run_binding(p,o)
    assert [v['transported'] for v in r['modes'].values()]==expected
    assert r['F_ready'] is False and r['real_anatomy_validated'] is False
    with np.load(o/'B1_planar.npz') as d:assert d['ply_source_row'].tolist()==[0,1,3]
    assert r['source_rows']==4


def test_digest_and_camera_rejection(tmp_path):
    p=fixture(tmp_path/'input');spec=json.loads(p.read_text());obs=p.parent/'obs.npz'
    with np.load(obs) as d:a={k:d[k] for k in d.files}
    a['K'][0,0]+=1;np.savez(obs,**a)
    with pytest.raises(ValueError,match='digest mismatch'):build(p)
    spec['files']['observation']['sha256']=digest(obs);p.write_text(json.dumps(spec))
    with pytest.raises(ValueError,match='mesh camera/image mismatch'):build(p)


def test_no_overwrite(tmp_path):
    p=fixture(tmp_path/'input');out=tmp_path/'out';run_binding(p,out)
    with pytest.raises(ValueError,match='independent'):run_binding(p,out)
    with pytest.raises(ValueError,match='independent'):run_binding(p,p.parent/'out')


def test_stratified_sampling():
    ids=np.arange(100);lab=np.array([0]*98+[1,2]);r=select_rows(ids,lab,5)
    assert len(set(r))==5 and set(lab[r])=={0,1,2}
    with pytest.raises(ValueError):select_rows(ids,lab,2)


def test_inventory_groups_and_seals(tmp_path):
    a=tmp_path/'a';a.mkdir();b=tmp_path/'b';b.mkdir();image=a/'a.JPG';Image.new('RGB',(4,5)).save(image)
    (a/'dup.jpg').write_bytes(image.read_bytes());(b/'same.jpg').write_bytes(image.read_bytes())
    job=tmp_path/'jobs'/'one';job.mkdir(parents=True);(job/'animation.json').write_text(json.dumps({'source':str(image),'kind':'image','frames':[{'name':'000000'}]}))
    np.savez(job/'cache.NPZ',depth=np.ones((4,5)))
    r=inventory({'one':[a],'two':[b]},[job.parent,tmp_path/'missing'],tmp_path/'out')
    assert len(r['views'])==3 and len(r['jobs'])==1 and len(r['candidates'])==1
    assert len(json.loads((tmp_path/'out'/'cases-one.json').read_text()))==1
    assert len(json.loads((tmp_path/'out'/'cases-two.json').read_text()))==1
    assert r['errors'][0]['error']=='missing root'


def test_box_guard():
    z=np.ones((31,31))*2;core=np.ones_like(z,dtype=bool);region=np.ones_like(z,dtype=int)
    K=np.array([[100.,0,15],[0,100,15],[0,0,1.]])
    p=np.array([0.,0.,2.]);C=np.eye(3)*.0001
    assert footprint_ok(p,C,K,z,region,core,1)
    region[15,16]=2
    assert not footprint_ok(p,C,K,z,region,core,1)


def test_multiview_coverage_and_no_duplicate(tmp_path):
    from qualify_real_binding import compare_views
    views={}
    for i in range(3):
        p=fixture(tmp_path/f'input-{i}');spec=json.loads(p.read_text());image=p.parent/'grid.png'
        Image.new('RGB',(101,101),(i,0,0)).save(image);h=digest(image);spec['files']['image']['sha256']=h
        for key in ('observation','mesh'):
            f=p.parent/spec['files'][key]['path']
            with np.load(f) as d:a={k:d[k] for k in d.files}
            a['image_sha256']=h;np.savez(f,**a);spec['files'][key]['sha256']=digest(f)
        p.write_text(json.dumps(spec));out=tmp_path/f'result-{i}';run_binding(p,out);views[str(i)]=out
    r=compare_views(views,'0',['2'],tmp_path/'multi.json',group='fixture')
    assert r['heldout']==['2'] and r['modes']['B1_planar']['fitting_union_faces']==1 and r['modes']['B1_planar']['views']['2']['role']=='holdout'
    with pytest.raises(ValueError,match='duplicate result'):compare_views({'0':views['0'],'1':views['0']},'0',[],tmp_path/'dup.json',group='fixture')
    (views['1']/'B1_planar.npz').write_bytes(b'tampered')
    with pytest.raises(ValueError,match='digest mismatch'):compare_views(views,'0',[],tmp_path/'bad.json',group='fixture')

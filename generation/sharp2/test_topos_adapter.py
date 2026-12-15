import numpy as np
import pytest
from topos_adapter import prepare, restore, read_obj, audit

OBJ="""v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
v 0 2 0
vt 0 0
vt 1 0
vt 1 1
vt 0 1
vt 2 0
vt 2 1
vt 3 1
f 1/1 2/2 3/3 4/4
f 4/5 3/6 5/7
"""


def load(tmp_path,name,s):
    p=tmp_path/name;p.write_text(s);return read_obj(p)


def test_normalization_inverse():
    p=np.array([[10.,2,3],[12,4,3],[11,2,6]])
    n=np.tile([0.,0.,1.],(3,1))
    R=np.array([[0.,0,1],[0,1,0],[-1,0,0]])
    a=prepare(p,n,R)
    assert a['points'].dtype==np.float32
    np.testing.assert_allclose(np.linalg.norm(a['points'],axis=1).max(),1,atol=1e-7)
    np.testing.assert_allclose(restore(a['points'],a['rotation'],a['center'],a['scale']),p,atol=1e-6)
    np.testing.assert_allclose(a['normals'],n@R.T)
    with pytest.raises(ValueError):prepare(p,n,np.diag([-1,1,1]))
    with pytest.raises(ValueError):prepare(np.ones_like(p),n,R)


def test_polygon_cycles_seams_and_geometry_change(tmp_path):
    a=load(tmp_path,'a.obj',OBJ)
    b=load(tmp_path,'b.obj',OBJ.replace('v 0 0 0','v 0 0 2').replace(
        'f 1/1 2/2 3/3 4/4\nf 4/5 3/6 5/7',
        'f 5/7 3/6 4/5\nf 3/3 4/4 1/1 2/2'))
    r=audit(a,b)
    assert r['uv_values_match'] and r['reversed_polygons']==1
    assert r['face_map']==[1,0] and not r['triangular']
    assert not r['rig_qualified'] and not r['F_ready']


def test_uv_change_and_diagonal_rejected(tmp_path):
    a=load(tmp_path,'a.obj',OBJ)
    b=load(tmp_path,'b.obj',OBJ.replace('vt 2 0','vt 2.01 0'))
    assert audit(a,b)['uv_mismatch_corners']==1
    c=load(tmp_path,'c.obj',OBJ.replace('1/1 2/2 3/3 4/4','1/1 3/3 2/2 4/4'))
    with pytest.raises(ValueError,match='polygon cycle'):audit(a,c)


def test_explicit_reindex(tmp_path):
    a=load(tmp_path,'a.obj',OBJ)
    b=load(tmp_path,'b.obj',OBJ.replace('1/1 2/2 3/3 4/4','2/1 1/2 3/3 4/4'))
    with pytest.raises(ValueError):audit(a,b)
    assert audit(a,b,candidate_to_reference=[1,0,2,3,4])['uv_values_match']
    with pytest.raises(ValueError,match='bijection'):audit(a,b,candidate_to_reference=[0,0,2,3,4])


def test_triangles_use_existing_match(tmp_path):
    a=load(tmp_path,'a.obj',OBJ.replace('f 1/1 2/2 3/3 4/4','f 1/1 2/2 3/3\nf 1/1 3/3 4/4'))
    r=audit(a,a)
    assert r['triangular'] and r['triangle_diagnostic']['status']=='combinatorial_match_only'


@pytest.mark.parametrize('bad',['f 1 2 3','f 1/1 1/2 3/3','f 1/1 2/2 9/3','f 1/1 2/2 3/3 4/4 5/5'])
def test_bad_obj(tmp_path,bad):
    with pytest.raises(ValueError):load(tmp_path,'a.obj',OBJ+bad+'\n')


def test_relative_indices(tmp_path):
    a=load(tmp_path,'a.obj',OBJ)
    b=load(tmp_path,'b.obj',OBJ.replace('f 4/5 3/6 5/7','f -2/-3 -3/-2 -1/-1'))
    assert audit(a,b)['uv_values_match']

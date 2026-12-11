import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from metric_handoff import transform_vertices,reprojection_gate

def test_transform():
    names='x y z rot_0 rot_1 rot_2 rot_3 scale_0 scale_1 scale_2 f_rest_0'.split()
    v=np.zeros(1,dtype=[(k,'f8') for k in names]); v['x']=1; v['rot_0']=1; v['scale_0']=2
    T=np.eye(4); T[:3,:3]=Rotation.from_euler('z',90,degrees=True).as_matrix(); T[0,3]=2
    o=transform_vertices(v,T); assert np.allclose([o['x'][0],o['y'][0]],[2,1]); assert o['scale_0']==2; assert np.allclose(o['rot_3'],2**-.5)
    v['f_rest_0']=1
    with pytest.raises(ValueError): transform_vertices(v,T)

def test_gate():
    p=np.array([[x,y,2.+.1*x] for x in np.linspace(-1,1,8) for y in np.linspace(-.5,.5,5)]); K=np.diag([100.,100.,1.]); I=np.eye(4); T=I.copy(); T[0,3]=.1; uv=100*p[:,:2]/p[:,2,None]
    assert reprojection_gate(p,uv,K,I,T,I)['accepted']
    assert not reprojection_gate(p,uv,K,I,I,T)['accepted']
    assert not reprojection_gate(p[:2],uv[:2],K,I,T,I)['accepted']


def test_repeated_points_rejected():
    p=np.tile([0.,0.,2.],(40,1)); I=np.eye(4)
    assert not reprojection_gate(p,np.zeros((40,2)),np.eye(3),I,I,I)['accepted']


def test_ply_atomic(tmp_path):
    pytest.importorskip("plyfile")
    from plyfile import PlyData,PlyElement
    from metric_handoff import transform_ply
    names='x y z rot_0 rot_1 rot_2 rot_3 scale_0 scale_1 scale_2'.split()
    v=np.zeros(2,dtype=[(k,'f4') for k in names]); v['rot_0']=1
    src=tmp_path/'source.ply'; dst=tmp_path/'candidate.ply'
    PlyData([PlyElement.describe(v,'vertex')]).write(str(src)); T=np.eye(4); T[0,3]=2
    transform_ply(src,dst,T); assert np.all(PlyData.read(str(dst))['vertex'].data['x']==2)
    before=dst.read_bytes(); T[0,0]=2
    with pytest.raises(ValueError): transform_ply(src,dst,T)
    assert dst.read_bytes()==before

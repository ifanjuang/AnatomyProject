import numpy as np
import pytest
from metric_pose_graph import solve, transform_gaussians, rigid
from scipy.spatial.transform import Rotation

def t(x):
    T=np.eye(4); T[0,3]=x; return T

def test_loop():
    r=solve(3,[(0,1,t(1.02),t(1)),(1,2,t(1.02),t(1)),(0,2,t(2.03),t(2))]); assert r['accepted']; assert np.allclose(r['camera_to_world']['2'],t(2),atol=1e-6)

def test_bad_loop():
    assert not solve(3,[(0,1,t(1),t(1)),(1,2,t(1),t(1)),(0,2,t(2),t(4))])['accepted']

def test_disconnected():
    assert solve(3,[(0,1,t(1),t(1))])['reason']=='disconnected_graph'

def test_tree():
    r=solve(3,[(0,1,t(1),t(1)),(1,2,t(1),t(1))]); assert r['accepted'] and not r['has_cycle'] and r['requires_independent_validation']

def test_scale():
    with pytest.raises(ValueError): rigid(np.diag([2,2,2,1]))

def test_covariance():
    T=t(2); T[:3,:3]=Rotation.from_euler('z',90,degrees=True).as_matrix(); m,c=transform_gaussians([[1,0,0]],[np.diag([4,1,2])],T); assert np.allclose(m,[[2,1,0]]); assert np.allclose(c,[np.diag([1,4,2])])

def test_manifest():
    from metric_pose_graph import audit_manifest
    edges=[]
    for a,b,x in [(0,1,1),(1,2,1),(0,2,2)]:
        edges.append(dict(a=a,b=b,report_data={'accepted':True},splatreg_report_data={'accepted':True,'transform':'se3','initial_transform_source_to_target':t(x).tolist(),'refined_transform_source_to_target':t(x).tolist()}))
    assert audit_manifest({'edges':edges},3)['accepted']


def test_two_views():
    r=solve(2,[(0,1,t(1),t(1.02))]); assert r['accepted'] and not r['has_cycle']; assert np.allclose(r['camera_to_world']['1'],t(1.02),atol=1e-6)

def test_order_and_weights():
    edges=[(0,1,t(1),t(1),1.),(1,2,t(1),t(1),1.),(0,2,t(2),t(2.04),.25)]
    a=solve(3,edges); b=solve(3,edges[::-1]); assert a==b and a['accepted']; assert a['camera_to_world']['2'][0][3]<2.02

def test_invalid_weight():
    with pytest.raises(ValueError): solve(2,[(0,1,t(1),t(1),0)])

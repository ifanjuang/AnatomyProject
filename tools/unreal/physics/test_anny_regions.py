import numpy as np
import pytest
from anny_regions import connected_patch, load_body


def test_component_excludes_disconnected_nearby_face():
    body = dict(vertices=np.array([[0.,0,0],[1,0,0],[0,1,0],[1,1,0],
                                   [.1,.1,.01],[.2,.1,.01],[.1,.2,.01]]),
                faces=np.array([[0,1,2],[1,3,2],[4,5,6]]))
    assert connected_patch(body, 0, 2.) == [0,1]


def test_reject_foreign_topology(tmp_path):
    path = tmp_path/'foreign.npz'
    np.savez(path,V=np.zeros((3,3)),T=np.array([[0,1,2]]),UVt=np.zeros((1,3,2)))
    with pytest.raises(ValueError, match='topology'):
        load_body(path)

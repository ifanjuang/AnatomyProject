import numpy as np
import pytest
from regional_shell import shell


def patch():
    return dict(vertices=np.array([[0,0,0],[.02,0,0],[.02,.02,0],[0,.02,0],
                                   [.04,0,0],[.04,.02,0]]),
                faces=[[0,1,2,3],[1,4,5,2]],
                corner_uv=[np.eye(4,2),np.ones((4,2))])


def test_patch():
    b = patch()
    r = shell(b, [1,0], [1,5,8])
    assert np.array_equal(r["source_faces"], [1,1,0,0])
    assert np.array_equal(r["source_vertices"][r["surface"][0]], [1,4,5])
    assert np.array_equal(r["corner_uv"][0], b["corner_uv"][1][:3])
    assert np.array_equal(r["rest"][:6], b["vertices"])
    assert np.allclose(r["rest"][-6:,2], -.014)
    assert r["tets"].shape == (36,4)


@pytest.mark.parametrize("ids,h", [([0,0],[1,2,3]), ([-1],[1,2,3]), ([1],[1,0,2])])
def test_reject(ids,h):
    with pytest.raises(ValueError):
        shell(patch(), ids, h)


def test_body_normals_on_complete_planar_patch():
    b = patch()
    a = shell(b, [0,1], [1,5,8])
    c = shell(b, [0,1], [1,5,8], normal_scope='body')
    assert np.array_equal(a['rest'], c['rest'])
    with pytest.raises(ValueError, match='scope'):
        shell(b, [0], [1,5,8], normal_scope='invalid')

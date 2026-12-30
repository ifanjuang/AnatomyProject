import numpy as np
import pytest

pytest.importorskip("scipy")
from gravity_free import Body
from paired_press import contact_area_mm2, judge, proxy, solve


def test_area_and_shared_interior():
    x = np.array([[0,0,0], [1,0,0], [0,1,0], [0,0,-1], [0,0,1]], float)*.001
    t = np.array([[0,1,2,3],[0,2,1,4]])
    assert contact_area_mm2(x, t[:1], 0) == pytest.approx(.5)
    assert contact_area_mm2(x, t, 0) == 0


@pytest.mark.parametrize("name", ["arm", "glute", "chest"])
def test_proxy_gates(name):
    x, t, pin, grid, depth = proxy(name)
    b = Body(x, t, pin, np.full(len(t), 25000.), (0,0,0))
    assert np.all(depth[pin] == 0)
    assert judge(b, x, x[pin], .1)["min_j"] == pytest.approx(1.)
    with pytest.raises(ValueError):
        judge(b, x, x[pin], 0.)
    with pytest.raises(ValueError):
        judge(b, x, x[pin]+.001, .1)
    with pytest.raises(ValueError):
        judge(b, -x, -x[pin], .1)


def test_contact_releases():
    x = np.array([[0,0,0], [.01,0,0], [0,.01,0], [0,0,.01]])
    pin = np.array([True, True, True, False])
    b = Body(x, np.array([[0,1,2,3]]), pin, np.array([30000.]), (0,0,0))
    y, f, _ = solve(b, x, x[pin], .009)
    assert f > 0 and y[-1,2] == pytest.approx(.009)
    z, f, _ = solve(b, y, x[pin], .012)
    assert f == 0
    np.testing.assert_allclose(z, x, atol=1e-7)

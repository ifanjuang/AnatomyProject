import numpy as np
import pytest

pytest.importorskip("scipy")
import paired_motion as pm


def test_cycle():
    assert pm.approach(0.) == pm.approach(.4) == pm.approach(.8) == 0.
    assert pm.approach(.2) == pm.approach(.3) == pytest.approx(.012)
    with pytest.raises(ValueError):
        pm.motion("arm", damping=-1)


def test_integrated_release(monkeypatch):
    x = np.array([[0.,0.,0.], [.08,0.,0.], [0.,.08,0.], [.02,.02,.08]])
    # Three connected tetrahedra with distinct material samples.
    def fixture(region):
        rest = np.vstack([x, [.08,.08,.05], [.08,0,.05]])
        tet = np.array([[0,1,2,3],[1,4,2,3],[1,5,4,3]])
        for t in tet:
            if np.linalg.det(rest[t[1:]]-rest[t[0]]) < 0:
                t[1],t[2] = t[2],t[1]
        return rest, tet, np.arange(6)!=3, np.arange(6), np.array([0.,1.,0.,1.,1.,1.])
    monkeypatch.setattr(pm, "proxy", fixture)
    a = pm.motion("test", hz=2000)
    assert a["frames"].shape == (161,6,3)
    assert a["frames"][:, :, 2].max() <= 1e-12
    assert max(a["force"]) > 0 and a["force"][-1] == 0
    assert a["min_j"] > 0
    assert abs(a["signal"][-1]) < abs(a["signal"][80])

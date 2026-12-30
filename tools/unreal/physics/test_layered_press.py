import numpy as np
import pytest

from layered_press import Profile, elastic, fixture, surface


def test_exact_uniaxial_solution():
    pytest.importorskip("scipy")
    c = fixture(Profile(), "uniform", 4)
    c["poisson"] = 0.
    nodes, force = elastic(c)
    np.testing.assert_allclose(nodes, c["rest"] * [1., .99, 1.], atol=1e-12)
    assert force == pytest.approx(30000*.01*.06**2)
    assert surface(c, nodes)["transfer_error_m"] < 1e-12


@pytest.mark.parametrize("fat", [.15, .25, .4])
def test_series_compliance(fat):
    pytest.importorskip("scipy")
    p = Profile(fat=fat)
    c = fixture(p, "aligned", 5)
    c["poisson"] = 0.
    nodes, force = elastic(c)
    compliance = (1-p.skin-fat)/p.muscle_pa + fat/p.fat_pa + p.skin/p.skin_pa
    assert force == pytest.approx(.01*.06**2/compliance)
    assert surface(c, nodes)["min_j"] > 0


def test_invalid_profile_and_transfer():
    for p in (Profile(fat=.9), Profile(skin=-.1), Profile(muscle_pa=np.nan)):
        with pytest.raises(ValueError):
            fixture(p, "aligned", 4)
    c = fixture(Profile(), "smooth", 4)
    with pytest.raises(ValueError):
        surface(c, -c["rest"])

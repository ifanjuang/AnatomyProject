import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hair_adjust import adjust, bezier, strand_noise


def hair(n=6, m=40, length=.2):
    P = np.zeros((n, m, 3))
    P[..., 0] = np.arange(n)[:, None] * .01
    P[..., 1] = -np.linspace(0, length, m)
    return P, np.full((n, m, 3), (.2, .1, .05))


def test_defaults_change_nothing_but_width():
    P, C = hair()
    Q, K, w = adjust(P, C)
    assert np.allclose(Q, P) and np.allclose(K, C)
    assert np.allclose(w[0], 1 - .75 * np.linspace(0, 1, 40) ** 2, atol=5e-3)


@pytest.mark.parametrize('length', [.5, 1.4])
def test_length_and_segments(length):
    P, C = hair()
    Q, K, w = adjust(P, C, length=length, segments=12)
    assert Q.shape == (6, 13, 3) and K.shape == Q.shape and w.shape == (6, 13)
    assert np.allclose(np.linalg.norm(np.diff(Q, axis=1), axis=-1).sum(1), .2 * length)


def test_frizz_keeps_roots_and_is_reproducible():
    P, C = hair()
    Q = adjust(P, C, frizz=1.)[0]
    assert np.allclose(Q[:, 0], P[:, 0]) and np.abs(Q - P).max() > .001
    assert np.array_equal(Q, adjust(P, C, frizz=1.)[0])


def test_color():
    P, C = hair()
    grey = adjust(P, C, saturation=0.)[1]
    assert np.allclose(grey[..., 0], grey[..., 2])
    assert np.allclose(adjust(P, C, stops=1.)[1], 2 * C)
    assert np.allclose(adjust(P, C, dye=(.5, .1, .1), dye_amount=1.)[1], (.5, .1, .1))


def test_reference_values_shared_with_the_preview():
    assert np.allclose([strand_noise(778, k)[777] for k in range(4)], [.120437, .392932, .404299, .144242], atol=1e-6)
    assert bezier((0, .9, 2, .1, 0, 1), .5) == pytest.approx(.875, abs=1e-3)


def test_unknown_option():
    with pytest.raises(ValueError):
        adjust(*hair(), lenght=1)

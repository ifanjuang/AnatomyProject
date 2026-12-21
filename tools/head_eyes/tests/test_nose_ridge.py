import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nose_ridge import advance_from_outline, smooth_ridge  # noqa: E402


def test_front_view_gives_no_depth():
    result = advance_from_outline([10, 10], [16, 16], [2.0, 0.1])
    assert result[0] == pytest.approx(3)
    assert np.isnan(result[1])


def test_hollow_ridge_becomes_straighter():
    t = np.linspace(0, 1, 14)
    hollow = 18 * t - 4 * np.sin(np.pi * t)
    advance = 18 * t - hollow
    advance[1] = np.nan
    result = smooth_ridge(advance, hollow)
    line = lambda z: np.abs(z - np.interp(t, [0, 1], z[[0, -1]])).max()  # noqa: E731
    assert line(hollow + result) < 0.5 * line(hollow)
    assert abs(result[0]) < 0.2


def test_unreadable_outline_is_refused():
    with pytest.raises(ValueError):
        smooth_ridge(np.full(14, np.nan), np.zeros(14))

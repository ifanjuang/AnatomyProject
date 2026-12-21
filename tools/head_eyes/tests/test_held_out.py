import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from held_out import choose_strength  # noqa: E402


def error(view, correction, strength):
    return abs(view - (0 if correction is None else correction * strength))


def test_shared_bias_is_corrected():
    strength, details = choose_strength([3.0, 3.2, 2.8], np.mean, error)
    assert strength == 1.0
    assert len(details) == 3


def test_photo_specific_change_is_refused():
    assert choose_strength([2.0, -2.0, 0.1], np.mean, error)[0] == 0.0


def test_one_photo_is_not_enough():
    assert choose_strength([3.0], np.mean, error)[0] == 0.0

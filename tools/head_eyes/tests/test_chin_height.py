import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chin_height import chin_weights, decide, gap_percent, turn  # noqa: E402


def face68(chin_drop=0.):
    p = np.zeros((68, 2))
    p[36:42] = [-30, 0]; p[42:48] = [30, 0]; p[48:68] = [0, 60]; p[30] = [0, 35]; p[8] = [0, 100 + chin_drop]
    return p


def test_gap_and_turn():
    assert abs(gap_percent(face68(6), [0, 100]) - 10) < 1e-9
    assert abs(turn(face68())) < 1e-9


def test_consistent_photos_move_the_chin():
    views = [4., 5., 3.5]
    h, rep = decide(lambda g, h: g + h, views)
    assert -5.5 <= h <= -3.5 and rep['held_out_gain'] < 0


def test_disagreeing_photos_keep_the_shape():
    h, rep = decide(lambda g, h: g + h, [4., -3., 5., -4.])
    assert h == 0 and rep['reason']


def test_single_photo_keeps_the_shape():
    assert decide(lambda g, h: g + h, [6.])[0] == 0


def test_weights_follow_chin_only():
    V = np.array([[0, -.076, .0], [0, -.05, .0], [.07, -.076, .0], [0, -.076, -.2]])
    w = chin_weights(V, chin=[0, -.076, 0], lips_low_y=-.05)
    assert w[0] > .99 and w[1] < 1e-6 and w[2] < .1 and w[3] == 0

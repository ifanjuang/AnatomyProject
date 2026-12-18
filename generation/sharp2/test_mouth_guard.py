import numpy as np
import pytest
from mouth_guard import guard_mask, guarded_core
from observed_uv_bake import bake
from test_observed_uv_bake import scene


def box(h=64, w=64, y=(30, 34), x=(28, 36)):
    m = np.zeros((h, w), bool); m[y[0]:y[1], x[0]:x[1]] = True
    return m


def test_guard_extends_downward_more_than_upward():
    m = box(); g = guard_mask(m, 10., drop=1., side=.1)
    assert g[m].all()
    assert g[43, 30] and not g[46, 30]          # 34-1+10 = down to row 43, side 1 px below that
    assert g[29, 30] and not g[27, 30]          # only the 1 px side margin above
    assert g[32, 27] and not g[32, 25]          # horizontal margin 1 px


def test_guard_rejects_bad_inputs():
    with pytest.raises(ValueError): guard_mask(np.zeros((8, 8), bool), 4.)
    with pytest.raises(ValueError): guard_mask(box(), 0.)
    with pytest.raises(ValueError): guard_mask(box().astype(np.uint8), 4.)


def test_guard_never_touches_source_core_in_place():
    c = np.ones((64, 64), bool); c0 = c.copy()
    out, r = guarded_core(c, box(), 8.)
    assert np.array_equal(c, c0) and out is not c and r['removed_pixels'] > 0


def test_bake_leaves_mouth_texels_unknown_not_filled():
    s = list(scene()); n = 64
    s[6], rep = guarded_core(s[6], box(n, n, (20, 24), (24, 40)), 8., drop=1., side=0.)
    d, r = bake(*s, size=(n, n))
    assert r['observed'] + r['unknown'] == n * n and r['ambiguous'] == 0
    assert r['unknown'] >= rep['removed_pixels'] > 0
    assert np.all(d['rgb'][d['provenance'] == 2] == 0)       # no fill, no padding
    assert np.all(d['provenance'][20:24, 24:40] == 2)
    assert d['provenance'][5, 5] == 1                         # elsewhere still observed


def test_guard_that_removes_everything_is_refused():
    with pytest.raises(ValueError): guarded_core(box(), box(), 8.)


from mouth_guard import mouth_offset, measured_guard


def pts(y):
    return np.array([[28., y], [32., y], [36., y]])


def test_offset_sign_and_value():
    o = mouth_offset(pts(40.), pts(30.), 10.)
    assert o['dy'] == pytest.approx(1.) and o['dx'] == pytest.approx(0.)
    assert mouth_offset(pts(25.), pts(30.), 10.)['dy'] == pytest.approx(-.5)


def test_within_tolerance_masks_nothing():
    c = np.ones((64, 64), bool)
    out, r = measured_guard(c, box(), 10., pts(30.5), pts(30.))
    assert r['action'] == 'accepted' and np.array_equal(out, c) and out is not c


def test_mesh_too_low_masks_span_only():
    c = np.ones((64, 64), bool); m = box()      # lips rows 30..33
    out, r = measured_guard(c, m, 10., pts(40.), pts(30.), side=0.)
    assert r['action'] == 'masked' and r['offset_iod']['dy'] == pytest.approx(1.)
    assert not out[30:44, 28:36].any() and out[45, 30] and out[28, 30]   # band ends near lips+offset


def test_mesh_too_high_masks_upward():
    c = np.ones((64, 64), bool)
    out, r = measured_guard(c, box(y=(40, 44)), 10., pts(30.), pts(40.), side=0.)
    assert not out[30:44, 28:36].any() and out[46, 30]


def test_measured_band_smaller_than_fixed_band():
    c = np.ones((64, 64), bool)
    a, _ = measured_guard(c, box(), 10., pts(35.), pts(30.))
    b, _ = guarded_core(c, box(), 10.)
    assert a.sum() > b.sum()


def test_offset_rejects_mismatched_points():
    with pytest.raises(ValueError): mouth_offset(pts(1.), pts(1.)[:2], 10.)


def test_stray_mislabelled_pixels_are_ignored():
    m = box(); m[60:62, 5:9] = True               # stray blob far from the mouth
    g = guard_mask(m, 10., drop=0., side=0.)
    assert g[31, 30] and not g[60:62, 5:9].any()

import numpy as np
import pytest
from depth_align import align_affine_depth, auto_depth_tolerance


def field(seed=0, n=80):
    rng = np.random.default_rng(seed); y, x = np.indices((n, n))
    ref = 3.5 + .1 * np.sin(x / 9.) + .05 * np.cos(y / 7.)
    return ref, rng


def test_recovers_scale_and_offset_with_outliers():
    ref, rng = field(); src = (ref - 2.25) / .73 + rng.normal(0, 1e-4, ref.shape)
    src[:4, :4] += 5                                   # gross outliers must be trimmed
    a, b, rep = align_affine_depth(src, ref, np.ones(ref.shape, bool))
    assert abs(a - .73) < 1e-3 and abs(b - 2.25) < 5e-3
    assert rep['residual_rel_median'] < 1e-3 and rep['n_used'] < rep['n_common']


def test_mask_and_invalid_pixels_ignored():
    ref, _ = field(); src = (ref - 1.) / .9; src[10:20, 10:20] = np.nan; ref2 = ref.copy(); ref2[30:40, 30:40] = -1
    m = np.ones(ref.shape, bool); m[:, :20] = False
    a, b, rep = align_affine_depth(src, ref2, m)
    assert abs(a - .9) < 1e-6 and rep['n_common'] < m.sum()


def test_refuses_weak_or_degenerate_fits():
    ref, _ = field()
    with pytest.raises(ValueError): align_affine_depth(np.full_like(ref, 2.), ref, np.ones(ref.shape, bool))     # no relief
    with pytest.raises(ValueError): align_affine_depth(ref, ref, np.zeros(ref.shape, bool))                   # no points
    with pytest.raises(ValueError): align_affine_depth(-ref, ref, np.ones(ref.shape, bool))                   # anti-correlated
    with pytest.raises(ValueError): align_affine_depth(ref, ref[:-1], np.ones(ref.shape, bool))
    with pytest.raises(ValueError): align_affine_depth(ref, ref, np.ones(ref.shape, int))


def test_tolerance_follows_residual_and_is_clipped():
    ref, rng = field(); src = (ref - 2.) / .8 + rng.normal(0, 2e-3, ref.shape)
    _, _, rep = align_affine_depth(src, ref, np.ones(ref.shape, bool))
    t = auto_depth_tolerance(rep); assert .001 <= t <= .035 and abs(t - 2.5 * rep['residual_rel_median']) < 1e-9 or t == .001
    assert auto_depth_tolerance(dict(rep, residual_rel_median=.5)) == .035
    assert auto_depth_tolerance(dict(rep, residual_rel_median=0.)) == .001
    with pytest.raises(ValueError): auto_depth_tolerance({'schema': 'x', 'residual_rel_median': 1})
    with pytest.raises(ValueError): auto_depth_tolerance(rep, lo=.05)

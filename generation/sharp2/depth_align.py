"""Affine alignment of an independent relative depth map to a mesh depth, and a tolerance derived from its residual.

Diagnostic only. The independent depth (for example a monocular pointmap z channel) has an unknown scale and offset,
so it is mapped to the mesh depth with z_mesh ~ a*z_src + b on pixels where both exist. The remaining relative
residual says how much the two disagree; `bake` then tests texels against a tolerance tied to that residual instead
of a hand-picked constant. Agreement between two learned models is not ground truth.
"""
import numpy as np

SCHEMA = 'sharp2.depth_align/1'


def align_affine_depth(z_src, z_ref, mask, *, min_points=500, rounds=6, clip_mad=3.0):
    """Robust (trimmed) least squares fit of z_ref ~ a*z_src + b. Returns (a, b, report); refuses weak fits."""
    s = np.asarray(z_src, dtype=np.float64); r = np.asarray(z_ref, dtype=np.float64); m = np.asarray(mask)
    if s.shape != r.shape or m.shape != s.shape or m.dtype != bool or s.ndim != 2:
        raise ValueError('invalid depth alignment inputs')
    m = m & np.isfinite(s) & np.isfinite(r) & (s > 0) & (r > 0)
    if int(m.sum()) < min_points:
        raise ValueError('too few common depth pixels to align')
    xs, ys = s[m], r[m]
    if np.ptp(xs) < 1e-6 * np.abs(xs).mean():
        raise ValueError('degenerate source depth (no relief to fit a scale)')
    keep = np.ones(len(xs), bool)
    for _ in range(rounds):
        X = np.stack([xs[keep], np.ones(int(keep.sum()))], 1)
        a, b = np.linalg.lstsq(X, ys[keep], rcond=None)[0]
        res = ys - (a * xs + b); c = np.median(res[keep])
        mad = 1.4826 * np.median(np.abs(res[keep] - c)) + 1e-12
        new = np.abs(res - c) < clip_mad * mad
        if new.sum() < min_points: raise ValueError('alignment rejected too many points')
        keep = new
    if a <= 0:
        raise ValueError('non-positive depth scale: sources are anti-correlated')
    rel = np.abs(ys[keep] - (a * xs[keep] + b)) / ys[keep]
    rep = dict(schema=SCHEMA, a=float(a), b=float(b), n_common=int(m.sum()), n_used=int(keep.sum()),
               residual_rel_median=float(np.median(rel)), residual_rel_p90=float(np.percentile(rel, 90)),
               note='Affine alignment of two learned depth estimates; agreement is not ground truth.')
    return float(a), float(b), rep


def auto_depth_tolerance(report, *, factor=2.5, lo=.001, hi=.035):
    """depth_tol = factor x median relative residual, clipped to what `bake` accepts (0 < tol <= .035)."""
    if report.get('schema') != SCHEMA or not np.isfinite(report['residual_rel_median']):
        raise ValueError('invalid alignment report')
    if not 0 < lo <= hi <= .035 or factor <= 0:
        raise ValueError('invalid tolerance bounds')
    return float(min(max(factor * report['residual_rel_median'], lo), hi))

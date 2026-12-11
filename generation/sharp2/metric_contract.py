"""Geometry scale contract shared by SHARP+DP2 export and tests.

Focal length is a camera intrinsic and is NEVER multiplied by scene scale.
Scene scaling must be uniform over Gaussian means and singular values.
The empirical ~3.4x offset below belongs to the historical injection diagnostic.
It is not a universal camera or normalization constant. Since Dev14.23.7A,
engine Enhanced uses sharp_metric_grade and never applies this correction.
"""
from __future__ import annotations
import math
import numpy as np

SHARP_INJECTION_NDC_SCALE = 3.4
SHARP_INJECTION_CORRECTION = 1.0 / SHARP_INJECTION_NDC_SCALE


def prepare_injection_depth(depth, fallback_far: float = 1000.0):
    """Return finite positive depth for the SHARP injection composer.

    Sharp_Depth_Injection's composer does not mask NaNs before inverse-depth
    pooling. Match its EXR loader contract: replace invalid/no-hit values with
    the largest valid finite depth (or a conservative fallback if none exists).
    """
    d=np.asarray(depth,dtype=np.float32)
    valid=np.isfinite(d)&(d>1e-6)
    if valid.any():
        far=float(np.max(d[valid]))
        if not math.isfinite(far) or far<=0:far=float(fallback_far)
    else:
        raise ValueError('No finite positive depth available for SHARP injection')
    out=d.copy();out[~valid]=np.float32(far)
    return out,far


def injection_scale_diagnostic(gaussian_z, target_depth, expected: float = SHARP_INJECTION_NDC_SCALE):
    """Distribution check for the documented uniform injection scale offset.

    SHARP has two flattened layers. Layer 0 occupies the first half of the
    flattened Gaussian array. exr_grade is a value-distribution remap, so we
    compare robust inner depth quantiles rather than pixel correspondences.
    This diagnostic validates the pinned compatibility contract. When the
    observed offset is uniform and lies inside the compatibility envelope, the
    downstream correction uses the measured median factor rather than blindly
    forcing 1/3.4. The documented ~3.4 factor remains an expectation/guardrail.
    """
    z=np.asarray(gaussian_z,dtype=np.float64).reshape(-1)
    if z.size<2 or z.size%2:raise ValueError('Unexpected SHARP Gaussian layer count')
    z=z[:z.size//2]
    z=z[np.isfinite(z)&(z>0)]
    d=np.asarray(target_depth,dtype=np.float64).reshape(-1)
    d=d[np.isfinite(d)&(d>0)]
    if min(z.size,d.size)<128:raise ValueError('Not enough valid depth samples for injection scale diagnostic')
    q=np.asarray([15.,30.,50.,70.,85.])
    zq=np.percentile(z,q);dq=np.percentile(d,q)
    ratios=np.divide(zq,dq,out=np.full_like(zq,np.nan),where=dq>0)
    ratios=ratios[np.isfinite(ratios)&(ratios>0)]
    if ratios.size<3:raise ValueError('Invalid injection scale diagnostic')
    measured=float(np.median(ratios))
    rel_mad=float(np.median(np.abs(ratios-measured))/max(measured,1e-12))
    max_rel_dev=float(np.max(np.abs(ratios-measured))/max(measured,1e-12))
    # Offset must behave like a UNIFORM similarity scale across robust depth quantiles.
    # The wide absolute envelope tolerates checkpoint drift; the shape gate catches
    # depth-dependent warping that a single world-scale correction cannot repair.
    status='passed' if 2.5<=measured<=4.5 and rel_mad<=0.20 and max_rel_dev<=0.15 else 'warning'
    correction=float(1.0/measured) if status=='passed' else None
    return {
        'status':status,
        'expected_ndc_scale':float(expected),
        'expected_correction':float(1.0/expected),
        'applied_correction':correction,
        'measured_distribution_scale':measured,
        'relative_mad':rel_mad,
        'max_relative_deviation':max_rel_dev,
        'accepted_range':[2.5,4.5],
        'max_relative_mad':0.20,
        'max_relative_deviation_limit':0.15,
        'quantile_ratios':[float(x) for x in ratios],
    }

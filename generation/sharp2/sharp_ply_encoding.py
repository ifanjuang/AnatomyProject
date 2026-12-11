"""Finite SHARP PLY opacity encoding, without modifying inference tensors.

The PLY stores logits in float32. Only exactly saturated probabilities need
an encoding convention; do not clamp interior values or repair invalid ones.
"""
import logging
from dataclasses import replace

# One float32 step immediately below 1.0; symmetric lower bound keeps logits
# and exp/logistic decoding finite on normal float32 renderer implementations.
ENDPOINT_EPS = 2.0 ** -24
log = logging.getLogger('sharp2')


def prepare(gaussians):
    import torch
    a = gaussians.opacities
    if not isinstance(a, torch.Tensor) or not a.is_floating_point():
        raise ValueError('SHARP opacity must be a floating tensor')
    if not bool((torch.isfinite(a) & (a >= 0) & (a <= 1)).all()):
        raise ValueError('Invalid SHARP opacity: nonfinite or outside [0,1]')
    zero = a == 0
    one = a == 1
    n0, n1 = (int(x) for x in torch.stack((zero.sum(), one.sum())).cpu().tolist())
    if not (n0 or n1):
        return gaussians, None
    # Promote half precision only for serialization, since its upper endpoint
    # cannot represent the float32 bound. All interior probabilities retain
    # their exact numerical value. The original model output is untouched.
    b = a.to(dtype=torch.float32) if a.dtype in (torch.float16, torch.bfloat16) else a
    b = torch.where(zero, ENDPOINT_EPS, torch.where(one, 1.0-ENDPOINT_EPS, b))
    out = gaussians._replace(opacities=b) if hasattr(gaussians, '_replace') else replace(gaussians, opacities=b)
    record = dict(policy='finite_fp32_endpoint_v1', zero=n0, one=n1,
                  rows=int(a.numel()), max_probability_change=ENDPOINT_EPS,
                  input_dtype=str(a.dtype), export_dtype=str(b.dtype))
    log.warning('SHARP PLY opacity endpoint encoding: %s', record)
    return out, record


def save(writer, gaussians, focal, hw, path):
    g, record = prepare(gaussians)
    writer(g, focal, hw, path)
    return record

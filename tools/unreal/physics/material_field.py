"""Reference material blending in rest space; SI units."""
import math

def smootherstep(t):
    t = min(1.0, max(0.0, t))
    return t*t*t*(t*(6*t-15)+10)

def radial_weight(distance, inner, outer):
    if not all(map(math.isfinite, (distance, inner, outer))) or not 0 <= inner < outer or distance < 0:
        raise ValueError("Invalid radial interval")
    return 1.0 - smootherstep((distance-inner)/(outer-inner))

def blend(values, weights, logarithmic=False):
    if not values or len(values) != len(weights):
        raise ValueError("Invalid blend dimensions")
    if any(not math.isfinite(w) or w < 0 for w in weights):
        raise ValueError("Invalid weights")
    if any(not math.isfinite(v) or (logarithmic and v <= 0) for v in values):
        raise ValueError("Invalid material value")
    total = math.fsum(weights)
    if total <= 0:
        raise ValueError("Unassigned region: explicit fallback required")
    result = math.fsum((w/total)*(math.log(v) if logarithmic else v)
                       for v,w in zip(values,weights))
    return math.exp(result) if logarithmic else result

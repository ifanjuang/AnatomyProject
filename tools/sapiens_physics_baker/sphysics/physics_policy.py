"""Backend-independent reference policy; no inference or solver dependency."""
from enum import Enum
from math import isfinite
from typing import Sequence


class PhysicsMode(str, Enum):
    DISABLED = "disabled"
    GENERIC = "generic"
    ADAPTIVE = "adaptive"
    ANATOMICAL = "anatomical"


def select_mode(*, enabled: bool, sphys_valid: bool,
                anatomical_proxy_valid: bool) -> PhysicsMode:
    """Validity must include geometry identity, scale and buffer compatibility."""
    if not enabled:
        return PhysicsMode.DISABLED
    if sphys_valid:
        return PhysicsMode.ANATOMICAL
    if anatomical_proxy_valid:
        return PhysicsMode.ADAPTIVE
    return PhysicsMode.GENERIC


def _vec3(value: Sequence[float]) -> tuple[float, float, float]:
    if len(value) != 3 or not all(isfinite(x) for x in value):
        raise ValueError("Expected finite 3-vector")
    return tuple(float(x) for x in value)


def incremental_gravity(*, current_local: Sequence[float],
                        reference_local: Sequence[float],
                        inverse_mass: float, kinematic: bool,
                        enabled: bool = True,
                        scale: float = 1.0) -> tuple[float, float, float]:
    """Acceleration in solver-local units, relative to observed equilibrium.

    Caller transforms world gravity into the current solver frame.
    Reference is captured in the original observed frame, not reset on rotation.
    Kinematic nodes and fixed anchors never receive gravity.
    Disabled gravity preserves observed rest shape (not a zero-g reconstruction).
    This is an incremental approximation, not an inverse elastostatic solve.
    """
    g = _vec3(current_local)
    ref = _vec3(reference_local)
    if not isfinite(inverse_mass) or inverse_mass < 0:
        raise ValueError("Invalid inverse mass")
    if not isfinite(scale) or scale < 0:
        raise ValueError("Invalid gravity scale")
    if kinematic or inverse_mass == 0 or not enabled:
        return (0.0, 0.0, 0.0)
    return tuple(scale * a - b for a, b in zip(g, ref))

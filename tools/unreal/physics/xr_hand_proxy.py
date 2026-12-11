"""OpenXR 26-joint hand collision proxies in right-handed Y-up meters.

Stable primitive IDs; no extrapolation across tracking loss. This module is
an offline geometry reference, not a contact solver or runtime XR provider.
"""
from dataclasses import dataclass
import numpy as np

JOINT_COUNT = 26
# Palm=0, wrist=1, thumb=2..5, index=6..10, middle=11..15,
# ring=16..20, little=21..25 (XR_EXT_hand_tracking ordering).
CHAINS = ((1,2,3,4,5), (1,6,7,8,9,10), (1,11,12,13,14,15),
          (1,16,17,18,19,20), (1,21,22,23,24,25))
SEGMENTS = tuple((a,b) for chain in CHAINS for a,b in zip(chain,chain[1:]))
# Additional palm bridges approximate its breadth rather than using a large sphere.
SEGMENTS += ((0,1),(0,7),(0,12),(0,17),(0,22),(7,12),(12,17),(17,22))

@dataclass(frozen=True)
class Capsule:
    primitive_id: int
    a: np.ndarray
    b: np.ndarray
    radius: float


def build_hand(side, positions, radii, tracked):
    """Return only currently tracked primitives, with explicit handedness.

    Radius 0 means unavailable; no invented radius used by the physical proxy.
    Radius uses max(endpoint radii), a conservative constant-radius envelope.
    Caller must convert engine coordinates and units before invoking this.
    """
    if side not in ("left","right"):
        raise ValueError("Invalid hand")
    p=np.asarray(positions,dtype=float)
    r=np.asarray(radii,dtype=float)
    valid=np.asarray(tracked)
    if p.shape!=(26,3) or r.shape!=(26,) or valid.shape!=(26,) or valid.dtype.kind!="b":
        raise ValueError("Expected 26 canonical joints")
    # Require positive finite radii, and reject implausibly large units.
    valid=valid & np.isfinite(p).all(axis=1) & np.isfinite(r) & (r>0) & (r<=.05)
    if not valid[0] or not valid[1]:
        return ()
    offset=0 if side=="left" else 100
    out=[]
    for i,(a,b) in enumerate(SEGMENTS):
        if valid[a] and valid[b]:
            length=np.linalg.norm(p[b]-p[a])
            if 1e-5<length<=.18:
                out.append(Capsule(offset+i,p[a].copy(),p[b].copy(),float(max(r[a],r[b]))))
    # Fingertip spheres ensure full distal coverage even if a segment is missing.
    for i,j in enumerate((5,10,15,20,25)):
        if valid[j] and np.linalg.norm(p[j]-p[1])<=.30:
            out.append(Capsule(offset+len(SEGMENTS)+i,p[j].copy(),p[j].copy(),float(r[j])))
    return tuple(out)


def signed_distance(points, primitive):
    """Distance to a constant-radius capsule; negative inside."""
    p=np.asarray(points,dtype=float)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all():
        raise ValueError("Invalid sample points")
    ab=primitive.b-primitive.a
    l2=float(ab@ab)
    u=np.clip((p-primitive.a)@ab/l2,0,1) if l2>0 else np.zeros(len(p))
    return np.linalg.norm(p-primitive.a-u[:,None]*ab,axis=1)-primitive.radius


class Pinch:
    """Hysteresis in metric surface gap; invalid tracking releases immediately."""
    def __init__(self, enter_m=.004, exit_m=.012):
        if not (np.isfinite([enter_m,exit_m]).all() and 0<=enter_m<exit_m):
            raise ValueError("Invalid pinch hysteresis")
        self.enter=enter_m
        self.exit=exit_m
        self.active=False

    def update(self, gap_m, tracked):
        if not tracked or not np.isfinite(gap_m):
            self.active=False
        elif self.active:
            self.active=gap_m<self.exit
        else:
            self.active=gap_m<=self.enter
        return self.active

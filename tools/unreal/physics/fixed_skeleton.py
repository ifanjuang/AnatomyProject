"""Offline fixed skeleton boundary reference; no native solver integration.

Capture the initial *posed* skeleton in asset-local metric coordinates, not
the bind/T pose and not world coordinates. Rigid bone frames are kinematic
throughout a simulation session. Soft attachment compliance is separate.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class FixedSkeleton:
    _frames: np.ndarray

    @classmethod
    def capture(cls, posed_bone_frames):
        f=np.asarray(posed_bone_frames,dtype=np.float64)
        if f.ndim!=3 or f.shape[1:]!=(4,4) or not len(f) or not np.isfinite(f).all():
            raise ValueError("Expected finite posed bone transforms")
        r=f[:,:3,:3]
        if (not np.allclose(f[:,3,:],[0,0,0,1],rtol=0,atol=1e-8)
                or not np.allclose(r@r.transpose(0,2,1),np.eye(3),rtol=0,atol=1e-7)
                or not np.allclose(np.linalg.det(r),1.,rtol=0,atol=1e-7)):
            raise ValueError("Rigid proper bone frames required; bake scale beforehand")
        f=f.copy()
        f.setflags(write=False)
        return cls(f)

    def poses(self):
        return self._frames.copy()

    def targets(self, bone_indices, bone_local_points):
        """Bone-local attachment coordinates -> frozen asset-local points.

        Only true rigid attachment nodes should be pinned. Skin, fat and other
        compliant attachments may use these targets with nonzero compliance.
        """
        i=np.asarray(bone_indices)
        p=np.asarray(bone_local_points,dtype=np.float64)
        if (i.ndim!=1 or i.dtype.kind not in "iu" or np.any(i<0)
                or np.any(i>=len(self._frames)) or p.shape!=(len(i),3)
                or not np.isfinite(p).all()):
            raise ValueError("Invalid bone attachment mapping")
        f=self._frames[i.astype(np.intp)]
        out=np.einsum("nij,nj->ni",f[:,:3,:3],p)+f[:,:3,3]
        if not np.isfinite(out).all():
            raise ValueError("Nonfinite attachment targets")
        return out

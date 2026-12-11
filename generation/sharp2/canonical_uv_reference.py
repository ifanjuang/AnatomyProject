"""CPU reference for already-qualified triangle bindings, NOT a mesh fitter.
Face-corner UVs are deliberately independent of geometric vertex indices.
"""
import numpy as np


def evaluate(triangles, corner_uv, barycentric, tangent_vectors, *, max_condition=1e6):
    """Return point, UV, local UV Jacobian and handedness for N explicit bindings.

    triangles (N,3,3), corner_uv (N,3,2) in one declared chart per row,
    barycentric (N,3), tangent_vectors (N,3,2) in the same frame and units.
    Caller must verify topology/UV digest, face IDs, chart IDs, visibility and
    anatomical correspondence; this routine never assigns a face or crosses a seam.
    Tangents must lie in the triangle plane. No wrapping, clamping or baking.
    """
    p,uv,b,t=(np.asarray(a,dtype=np.float64) for a in (triangles,corner_uv,barycentric,tangent_vectors))
    if p.ndim!=3 or p.shape[1:]!=(3,3) or len(p)==0:
        raise ValueError('invalid triangles')
    n=len(p)
    if uv.shape!=(n,3,2) or b.shape!=(n,3) or t.shape!=(n,3,2) or not all(np.isfinite(a).all() for a in (p,uv,b,t)):
        raise ValueError('invalid binding arrays')
    if not np.isfinite(max_condition) or max_condition<1 or (b<0).any() or (b>1).any() or not np.allclose(b.sum(1),1,rtol=0,atol=1e-8):
        raise ValueError('invalid barycentric coordinates or condition threshold')
    E=np.stack((p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=-1)
    U=np.stack((uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]),axis=-1)
    for mat in (E,U,t):
        s=np.linalg.svd(mat,compute_uv=False)
        if (s[:,0]<=0).any() or (s[:,1]<=s[:,0]/max_condition).any():
            raise ValueError('degenerate geometry, UV or tangent frame')
    coeff=np.linalg.pinv(E)@t
    if (np.linalg.norm(E@coeff-t,axis=(1,2))>1e-7*np.linalg.norm(t,axis=(1,2))).any():
        raise ValueError('tangents not in triangle plane')
    J=U@coeff
    # Handedness of UV relative to the supplied tangent pair, NOT a global normal sign.
    return dict(point=np.einsum('ni,nij->nj',b,p),uv=np.einsum('ni,nij->nj',b,uv),jacobian=J,handedness=np.sign(np.linalg.det(J)).astype(np.int8))

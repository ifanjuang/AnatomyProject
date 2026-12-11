import numpy as np
from scipy.spatial.transform import Rotation
from sh_rotation import basis, rotate_rest


def test_directional_invariance():
    rng=np.random.default_rng(42); R=Rotation.from_rotvec([.4,-.7,.2]).as_matrix()
    d=rng.normal(size=(100,3)); d/=np.linalg.norm(d,axis=1)[:,None]
    for degree in (1,2,3):
        n=(degree+1)**2-1; keys=[f'f_rest_{i}' for i in range(3*n)]
        v=np.zeros(4,dtype=[(k,'f8') for k in keys]); coeff=rng.normal(size=(4,3*n))
        for j,k in enumerate(keys): v[k]=coeff[:,j]
        out=v.copy(); rotate_rest(v,out,R); actual=np.column_stack([out[k] for k in keys])
        A=np.column_stack([basis(d,l) for l in range(1,degree+1)]); B=np.column_stack([basis(d@R,l) for l in range(1,degree+1)])
        for c in range(3): assert np.allclose(actual[:,c*n:(c+1)*n]@A.T,coeff[:,c*n:(c+1)*n]@B.T,atol=1e-12)

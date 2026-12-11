import numpy as np
import types
from engine import scale_gaussians

def test_scene_scale_multiplies_xyz_and_gaussian_size_only():
    g=types.SimpleNamespace(
        mean_vectors=np.array([[[1.,2.,3.]]]),
        singular_values=np.array([[[.1,.2,.3]]]),
        quaternions=np.array([[[1.,0.,0.,0.]]]),
        colors=np.array([[[.2,.3,.4]]]),
        opacities=np.array([[.5]]),
    )
    # scale_gaussians supports dataclass / namedtuple in production; use a tiny
    # namedtuple-shaped object here so the exact field contract is explicit.
    from collections import namedtuple
    G=namedtuple('G','mean_vectors singular_values quaternions colors opacities')
    src=G(g.mean_vectors,g.singular_values,g.quaternions,g.colors,g.opacities)
    out=scale_gaussians(src,2.5)
    assert np.allclose(out.mean_vectors,src.mean_vectors*2.5)
    assert np.allclose(out.singular_values,src.singular_values*2.5)
    assert np.array_equal(out.quaternions,src.quaternions)
    assert np.array_equal(out.colors,src.colors)
    assert np.array_equal(out.opacities,src.opacities)

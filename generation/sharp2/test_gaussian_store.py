import numpy as np
import pytest
from gaussian_store import GaussianStore

def test_sparse_patch():
    d=dict(ids=np.array([9,2]),means=np.zeros((2,3)),scales=np.ones((2,3)),quats=np.array([[1.,0,0,0]]*2),opacities=np.ones(2))
    s=GaussianStore(d)
    c=s.patched([2],{'means':np.ones((1,3))})
    np.testing.assert_array_equal(c['means'],[[0,0,0],[1,1,1]])
    assert not s.snapshot()['means'].any()
    with pytest.raises(ValueError): s.patched([2],{'scales':-np.ones((1,3))})
    with pytest.raises(ValueError): s.patched([3],{'means':np.ones((1,3))})

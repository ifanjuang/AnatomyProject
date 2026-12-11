import numpy as np
import pytest
from raster_migration import save_dense,compare_dense


def fixture():
    return dict(rgb=np.full((1,64,64,3),.2,np.float32),alpha=np.full((1,64,64,1),.6,np.float32),
                rgb_ed=np.full((1,64,64,4),.3,np.float32),alpha_ed=np.full((1,64,64,1),.6,np.float32),
                **{f'grad_{k}':np.ones((2,n),np.float32) for k,n in [('means',3),('quats',4),('scales',3),('opacities',1),('colors',3)]})


def test_dense_parity_and_mismatch(tmp_path):
    f=tmp_path/'dense.npz';data=fixture();save_dense(f,data)
    assert compare_dense(f,data)['status']=='passed'
    data['rgb'][0,0,0,0]+=.01
    with pytest.raises(AssertionError,match='dense cross-version rgb'):compare_dense(f,data)


def test_expected_depth_ignores_only_negligible_alpha(tmp_path):
    f=tmp_path/'dense.npz';data=fixture();data['alpha_ed'][0,0,0,0]=0;save_dense(f,data)
    data['rgb_ed'][0,0,0,3]=30
    assert compare_dense(f,data)['status']=='passed'
    data['rgb_ed'][0,0,1,3]=30
    with pytest.raises(AssertionError):compare_dense(f,data)


def test_nonfinite_or_incomplete_fails(tmp_path):
    data=fixture();data['grad_means'][0,0]=np.nan
    with pytest.raises(ValueError):save_dense(tmp_path/'bad.npz',data)
    data=fixture();del data['grad_colors']
    with pytest.raises(ValueError):save_dense(tmp_path/'bad.npz',data)

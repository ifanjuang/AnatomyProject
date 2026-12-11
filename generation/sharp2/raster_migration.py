"""Small fixed-scene dense backend parity fixture, independent of CUDA import."""
from pathlib import Path
import numpy as np

FIELDS=('rgb','alpha','rgb_ed','alpha_ed','grad_means','grad_quats','grad_scales','grad_opacities','grad_colors')


def _check(data):
    if set(data)!=set(FIELDS):raise ValueError('incomplete dense parity fixture')
    for key in FIELDS:
        x=data[key]
        if not isinstance(x,np.ndarray) or x.size==0 or not np.isfinite(x).all():
            raise ValueError(f'invalid parity fixture: {key}')
    if data['rgb'].shape!=(1,64,64,3) or data['alpha'].shape!=(1,64,64,1) or data['rgb_ed'].shape!=(1,64,64,4) or data['alpha_ed'].shape!=(1,64,64,1):
        raise ValueError('unexpected dense probe grid')


def save_dense(path,data):
    _check(data)
    with Path(path).open('xb') as f:np.savez(f,**data)


def compare_dense(path,data):
    _check(data)
    with np.load(path,allow_pickle=False) as archive:
        reference={k:archive[k] for k in archive.files}
    _check(reference)
    report={}
    for k in FIELDS:
        a,b=data[k],reference[k]
        if a.shape!=b.shape:raise ValueError(f'dense parity shape mismatch: {k}')
        if k=='rgb_ed':
            # Expected depth is numerically unstable at negligible alpha. RGB and
            # both alpha images are checked everywhere independently.
            mask=(data['alpha_ed'][...,0]>.1)&(reference['alpha_ed'][...,0]>.1)
            if not mask.any():raise ValueError('no common expected-depth support')
            np.testing.assert_allclose(a[...,:3],b[...,:3],atol=2e-5,rtol=2e-4,err_msg=k+' RGB')
            a,b=a[...,3][mask],b[...,3][mask]
        atol,rtol=(2e-5,2e-4) if not k.startswith('grad_') else (2e-5,2e-3)
        np.testing.assert_allclose(a,b,atol=atol,rtol=rtol,err_msg='dense cross-version '+k)
        report[k]=float(np.max(np.abs(a-b)))
    return {'status':'passed','max_abs_errors':report,'fixture':'single_camera_two_gaussians_64x64'}

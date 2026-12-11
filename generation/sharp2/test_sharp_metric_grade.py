"""CPU contract fixtures, not a native checkpoint or CUDA qualification."""
from collections import namedtuple
import numpy as np
import pytest
import torch
from sharp_metric_grade import radial_means, predict_metric_grade, _fit_target

G = namedtuple('G','mean_vectors singular_values quaternions colors opacities')
Base = namedtuple('Base','tensor mean_x_ndc')


class Composer(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.bad_z = False
        self.bad_q = False
    def _mean_activation(self,base,delta):
        # Activated coordinates include the upstream inverse-depth epsilon.
        z=1/(base[:,2:3]+.001)
        return torch.cat((base[:,:2]*z,z),dim=1)
    def forward(self,*,delta,base_values,global_scale,flatten_output=True):
        p=self._mean_activation(base_values.tensor,delta)
        xyz=p.permute(0,2,3,4,1).flatten(1,3)*global_scale[:,None,None]
        if self.bad_z: xyz[...,2]*=1.1
        size=torch.ones_like(xyz)*.02*global_scale[:,None,None]
        q=torch.zeros((*xyz.shape[:-1],4));q[...,0]=0 if self.bad_q else 1
        return G(xyz,size,q,torch.ones_like(xyz)*.5,torch.ones_like(xyz[...,0])*.5)


def fixture(scale):
    h,w=12,16;focal=10.
    y,x=torch.meshgrid(torch.linspace(-.4,.4,h),torch.linspace(-.5,.5,w),indexing='ij')
    z=torch.linspace(1.,4.,h*w).reshape(h,w)
    z=torch.stack((z,z*1.25))
    base=torch.stack((x.expand_as(z),y.expand_as(z),1/z-.001))[None]
    class Predictor:
        def __init__(self):
            self.gaussian_composer=Composer(); self.calls=0; self.scale=scale
        def __call__(self,image,disparity):
            self.calls+=1
            return self.gaussian_composer(delta=None,base_values=Base(base,base[:,0:1]),global_scale=torch.tensor([self.scale]))
    obj=Predictor()
    def predict(p,image,f,device):
        return p(torch.zeros((1,3,*image.shape[:2])),torch.tensor([f/image.shape[1]]))
    def curve(native,prior,**kwargs):
        assert kwargs['sky_abs_max']==float('inf')
        return lambda depth: np.asarray(depth)*1.7
    return obj, np.zeros((h,w,3),np.uint8), focal, np.linspace(2.,6.,h*w,dtype=np.float32).reshape(h,w),predict,curve


@pytest.mark.parametrize('scale',[.15,.8512,1.,3.4,8.])
def test_exact_per_frame_scale_not_empirical_constant(scale):
    p,img,f,d,predict,curve=fixture(scale); report={}; snapshots=[]
    g=predict_metric_grade(p,img,f,d,'cpu','histogram',0.,report,predict=predict,build_curve=curve,native_callback=lambda g,r:snapshots.append(g))
    assert p.calls==1 and report['status']=='passed'
    assert report['neural_forward_calls']==report['composer_replay_calls']==1
    assert report['retained_composer_tensor_storage_bytes']>0
    assert report['native_global_scale']==pytest.approx(scale)
    assert report['applied_correction']==1.0
    torch.testing.assert_close(g.mean_vectors,snapshots[0].mean_vectors*1.7)
    assert report['layer_order_crossings']==0
    assert report['ray_drift_px']['max']<1e-4
    assert report['grade']['log_slope']['median']==pytest.approx(1.,abs=1e-5)
    assert '_mean_activation' not in vars(p.gaussian_composer)
    assert not p.gaussian_composer._forward_pre_hooks


def test_activation_preserves_epsilon_and_layers_with_nonlinear_target():
    means=torch.tensor([1.,2.,3.,5.,4.,6.]).reshape(1,3,2,1,1)
    got=radial_means(means,.8512,torch.tensor([[2.]]))
    torch.testing.assert_close(got[0,2,0]*.8512,torch.tensor([[2.]]))
    torch.testing.assert_close(got[0,2,1]/got[0,2,0],means[0,2,1]/means[0,2,0])
    torch.testing.assert_close(got[:,:2]/got[:,2:3],means[:,:2]/means[:,2:3])


@pytest.mark.parametrize('what',['wrong_native_z','camera_drift','bad_rotation','bad_target','ray_drift','depth_order','double_predict','skip_predict'])
def test_failed_candidates_restore_hooks_and_report_failure(what):
    p,img,f,d,predict,curve=fixture(.85); report={}
    def modified(proxy,image,f,device):
        if what=='wrong_native_z':p.gaussian_composer.bad_z=True
        if p.calls==1:
            if what=='camera_drift':f*=1.1
            if what=='bad_rotation':p.gaussian_composer.bad_q=True
            if what=='skip_predict':return native[0]
        g=predict(proxy,image,f,device)
        if what=='ray_drift' and len(native):g.mean_vectors[...,0]+=g.mean_vectors[...,2]
        if what=='double_predict':predict(proxy,image,f,device)
        return g
    native=[]
    if what=='bad_target':curve=lambda *a,**k:lambda z:np.zeros_like(z)
    if what=='depth_order':curve=lambda *a,**k:lambda z:10.-np.asarray(z)
    with pytest.raises(ValueError):
        predict_metric_grade(p,img,f,d,'cpu','histogram',0.,report,predict=modified,build_curve=curve,native_callback=lambda g,r:native.append(g))
    assert report['status']=='failed'
    assert '_mean_activation' not in vars(p.gaussian_composer)
    assert not p.gaussian_composer._forward_pre_hooks


def test_constant_prior_does_not_flatten_native_relief():
    z=np.linspace(1,5,192,dtype=np.float32).reshape(12,16)
    target,report=_fit_target(z,np.ones_like(z)*3,'histogram',0.,lambda *a,**k:pytest.fail('degenerate fit'))
    np.testing.assert_allclose(z,target)
    assert report['method']=='degenerate_distribution_uniform_median'


def test_invalid_prior_not_replaced_with_far_depth():
    z=np.linspace(1,5,192,dtype=np.float32).reshape(12,16)
    d=z.copy();d[0]=np.nan;d[1,0]=-1
    def builder(native,prior,**kwargs):
        assert np.isnan(prior[0]).all() and np.isnan(prior[1,0]);return lambda x:x
    target,report=_fit_target(z,d,'histogram',0.,builder)
    assert report['valid_prior_pixels']==175
    np.testing.assert_array_equal(target,z)


def test_pinned_native_composer_and_grade_when_installed():
    """Use the actual pinned upstream modules on the installed worker, no weights.

    This is distinct from the lightweight CPU fixtures above. Missing optional
    upstream packages are allowed only on a development host without them.
    """
    import importlib.util
    if any(importlib.util.find_spec(n) is None for n in ('sharp','sharp_ext')):
        pytest.skip('Pinned upstream SHARP/Sharp_Depth_Injection not installed on development host')
    from sharp.models.composer import GaussianComposer
    from sharp.models.initializer import GaussianBaseValues
    from sharp.models.params import DeltaFactor
    from sharp.utils.gaussians import unproject_gaussians
    from sharp_ext.depth_grade import build_grade_curve
    h,w,l=12,16,2;f=20.;scale=.8512
    y,x=torch.meshgrid(torch.linspace(-.75,.75,h),torch.linspace(-.75,.75,w),indexing='ij')
    z0=torch.linspace(1.,4.,h*w).reshape(h,w)
    z=torch.stack((z0,z0*1.25))[None,None]
    xyshape=(1,1,l,h,w);shape=(1,3,l,h,w)
    q=torch.zeros((1,4,l,h,w));q[:,0]=1
    base=GaussianBaseValues(mean_x_ndc=x.expand(xyshape),mean_y_ndc=y.expand(xyshape),
        mean_inverse_z_ndc=1/z,scales=torch.full(shape,.02),quaternions=q,
        colors=torch.full(shape,.5),opacities=torch.tensor([.5]))
    composer=GaussianComposer(delta_factor=DeltaFactor(),min_scale=.1,max_scale=10.,
        color_activation_type='sigmoid',opacity_activation_type='sigmoid',color_space='linearRGB',
        base_scale_on_predicted_mean=True)
    class Predictor:
        gaussian_composer=composer
        calls=0
        def __call__(self,image,disparity):
            self.calls+=1
            return self.gaussian_composer(delta=torch.zeros((1,14,l,h,w)),base_values=base,global_scale=torch.tensor([scale]))
    p=Predictor()
    intr=torch.tensor([[f,0,w/2,0],[0,f,h/2,0],[0,0,1,0],[0,0,0,1]],dtype=torch.float32)
    def predict(p,image,focal,device):
        ndc=p(torch.zeros((1,3,*image.shape[:2])),torch.tensor([focal/image.shape[1]]))
        return unproject_gaussians(ndc,torch.eye(4),intr,(w,h))
    prior=(scale/(1/z0+.001)*1.5).numpy()
    r={};g=predict_metric_grade(p,np.zeros((h,w,3),np.uint8),f,prior,'cpu','histogram',0.,r,predict=predict,build_curve=build_grade_curve)
    np.testing.assert_allclose(g.mean_vectors[0,:h*w,2].numpy().reshape(h,w),prior,rtol=2e-4)
    assert r['status']=='passed' and r['layer_order_crossings']==0
    assert r['native_global_scale']==pytest.approx(scale)
    assert p.calls==1 and r['composer_replay_calls']==1

    # Exercise the actual pinned upstream predict_image adapter as well, not
    # only the small custom unprojection above. Compare to the former two
    # full composer calls on the very same deterministic fixture.
    from sharp.cli.predict import predict_image
    from sharp.utils.gaussians import compose_covariance_matrices
    from sharp_metric_grade import _capture,_observed_xyz
    image=np.zeros((h,w,3),np.uint8);device=torch.device('cpu');r2={}
    actual=predict_metric_grade(p,image,f,prior,device,'histogram',0.,r2)
    assert p.calls==2 and r2['neural_forward_calls']==r2['composer_replay_calls']==1
    with torch.inference_mode():
        with _capture(composer) as first:
            old_native=predict_image(p,image,f,device)
        xyz,_=_observed_xyz(old_native,first)
        target,_=_fit_target(xyz[0,...,2],prior,'histogram',0.,build_grade_curve)
        with _capture(composer,target):
            old_corrected=predict_image(p,image,f,device)
        assert p.calls==4
        for key in ('mean_vectors','colors','opacities'):
            torch.testing.assert_close(getattr(actual,key),getattr(old_corrected,key),rtol=2e-5,atol=2e-6)
        # SVD sign and basis choices are not a physical difference.
        torch.testing.assert_close(compose_covariance_matrices(actual.quaternions,actual.singular_values),
            compose_covariance_matrices(old_corrected.quaternions,old_corrected.singular_values),rtol=2e-4,atol=1e-8)


def test_paired_proxy_does_not_confuse_histogram_with_geometry():
    from sharp_metric_grade import _paired_prior_audit
    h,w=12,16;f=20.
    v,u=np.meshgrid(np.arange(h)+.5,np.arange(w)+.5,indexing='ij')
    z=np.linspace(1.,4.,h*w).reshape(h,w)
    xyz=np.stack(((u-w/2)*z/f,(v-h/2)*z/f,z),axis=-1)[None]
    prior=(z[::-1,::-1]*1.7).copy()
    r=_paired_prior_audit(xyz,xyz*1.7,prior,f)
    assert r['matched_unique_pixels']==h*w and r['prior_pixel_coverage']==1.
    assert r['corrected']['absolute_log_error']['p95']>1.
    assert r['shape_comparison']=='no_material_proxy_difference'
    r=_paired_prior_audit(xyz,xyz*2.7,z*1.7,f)
    assert r['shape_comparison']=='worse_than_scale_only_on_at_least_one_statistic'
    assert r['scale_only']['scale']==pytest.approx(1.7)


def test_paired_proxy_fixed_support_and_duplicate_pixels():
    from sharp_metric_grade import _paired_prior_audit
    h,w=12,16;f=20.
    v,u=np.meshgrid(np.arange(h)+.5,np.arange(w)+.5,indexing='ij')
    z=np.ones((h,w))*2.
    xyz=np.stack(((u-w/2)*z/f,(v-h/2)*z/f,z),axis=-1)[None]
    duplicate=np.concatenate((xyz,xyz*4),axis=2)
    prior=z.copy();prior[0]=np.nan
    candidate=duplicate.copy();candidate[...,0]+=candidate[...,2]*.03
    # Candidate projections are intentionally moved: correspondence remains fixed.
    r=_paired_prior_audit(duplicate,candidate,prior,f)
    assert r['matched_unique_pixels']==(h-1)*w
    assert r['corrected']['absolute_log_error']['max']<1e-10
    r=_paired_prior_audit(duplicate,candidate,np.full_like(prior,np.nan),f)
    assert r['shape_comparison']=='insufficient_support'


def test_plateau_is_reported_as_unqualified_geometry_not_numerical_failure():
    p,img,f,d,predict,_=fixture(1.); report={}
    predict_metric_grade(p,img,f,d,'cpu','histogram',0.,report,predict=predict,
        build_curve=lambda *a,**k:lambda z:np.maximum(z,2.5))
    assert report['status']=='passed'
    assert report['grade']['log_interval_fraction_below_0_05']>.5
    assert 'sampled_grade_has_near_flat_depth_intervals' in report['geometry_risk_flags']
    assert report['reconstruction_quality_status']=='unqualified'


def test_replay_does_not_reuse_prior_frame_inputs():
    p,img,f,d,predict,curve=fixture(.85)
    r1={};g1=predict_metric_grade(p,img,f,d,'cpu','histogram',0.,r1,predict=predict,build_curve=curve)
    p.scale=2.3
    r2={};g2=predict_metric_grade(p,img,f,d,'cpu','histogram',0.,r2,predict=predict,build_curve=curve)
    assert p.calls==2 and r2['native_global_scale']==pytest.approx(2.3)
    torch.testing.assert_close(g2.mean_vectors,g1.mean_vectors*(2.3/.85))
    assert not p.gaussian_composer._forward_pre_hooks


def test_native_callback_failure_cannot_leave_capture_hooks():
    p,img,f,d,predict,curve=fixture(.85);r={}
    def fail(*_):raise OSError('native export failed')
    with pytest.raises(OSError,match='native export'):
        predict_metric_grade(p,img,f,d,'cpu','histogram',0.,r,predict=predict,build_curve=curve,native_callback=fail)
    assert p.calls==1 and r['status']=='failed' and r['composer_replay_calls']==0
    assert not p.gaussian_composer._forward_pre_hooks and '_mean_activation' not in vars(p.gaussian_composer)
    r={};predict_metric_grade(p,img,f,d,'cpu','histogram',0.,r,predict=predict,build_curve=curve)
    assert r['status']=='passed' and p.calls==2

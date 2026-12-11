"""Pinned ML-SHARP metric grading adapter (single still/frame, batch=1).

The native initializer supplies a per-image scale S to GaussianComposer.forward.
Mean activation returns normalized homogeneous ray positions. Composer multiplies
means AND scales by S before camera unprojection (which preserves Z). Apply the
external grade to native metric Z, then scale normalized means along their rays
BEFORE the composer computes its size activation. No empirical 3.4 correction.

This is a distribution-grade comparison baseline, not a local geometry solver.
No external package is edited. Temporary hooks are restored even on exceptions.
The adapter is intentionally restricted to the pinned LHW flattened layout.
"""
from __future__ import annotations
from contextlib import contextmanager
import math
import time
import numpy as np
import torch

SCHEMA = 'sharp2.metric_grade/1'
Z_RTOL = 2e-4
RAY_PIXEL_LIMIT = .5


def _positive(x):
    return bool(torch.isfinite(x).all() and (x > 0).all())


def _quantiles(x):
    x = np.asarray(x, dtype=np.float64).reshape(-1)
    x = x[np.isfinite(x)]
    if not x.size:
        return None
    return dict(zip(('min','p05','median','p95','p99','max'),
                    map(float,np.percentile(x,[0,5,50,95,99,100]))))


def _numpy(t):
    return t.detach().float().cpu().numpy()


def _scale_value(value):
    if value is None:
        return 1.0
    if not isinstance(value, torch.Tensor) or value.shape != (1,) or not _positive(value):
        raise ValueError('Unexpected SHARP global_scale: expected positive batch-1 scalar')
    return float(value.item())


def radial_means(means, scale, target):
    """Change layer-0 camera Z, preserving each ray and native Z-layer ratios.

    ``means`` is [1,3,L,H,W] in SHARP normalized space. The native mean
    activation has already accounted for its inverse-depth epsilon. Scaling
    the *activated means* therefore avoids duplicating that nonlinearity.
    """
    if means.ndim != 5 or means.shape[:2] != (1,3) or means.shape[2] < 1:
        raise ValueError('Unexpected SHARP normalized mean shape')
    if not math.isfinite(scale) or scale <= 0 or not torch.is_floating_point(means):
        raise ValueError('Invalid native normalization')
    if not torch.isfinite(means).all() or not _positive(means[:,2]):
        raise ValueError('Invalid native mean coordinates')
    target = torch.as_tensor(target, device=means.device, dtype=means.dtype)
    if target.shape != means.shape[-2:] or not _positive(target):
        raise ValueError('Invalid metric grade target')
    ratio = (target / scale) / means[0,2,0]
    result = means * ratio[None,None,None]
    if not torch.isfinite(result).all() or not _positive(result[:,2]):
        raise ValueError('Metric grade generated invalid normalized means')
    return result


@contextmanager
def _capture(composer, target=None, *, retain_inputs=False):
    """Instrument exactly one native composer call; fail closed on API drift."""
    state = dict(calls=0, activations=0)
    original = composer._mean_activation
    # Preserve the descriptor rather than leaving a bound method on the instance.
    had_instance = '_mean_activation' in vars(composer)
    old_instance = vars(composer).get('_mean_activation')

    def before(module, args, kwargs):
        state['calls'] += 1
        if state['calls'] != 1 or args or not {'delta','base_values','global_scale'} <= kwargs.keys():
            raise ValueError('Unsupported SHARP composer call contract')
        if kwargs.get('flatten_output',True) is not True:
            raise ValueError('SHARP composer must return flattened LHW')
        base = kwargs['base_values'].mean_x_ndc
        if base.ndim != 5 or base.shape[:2] != (1,1):
            raise ValueError('Unexpected SHARP native grid')
        state['grid'] = tuple(map(int,base.shape[2:]))
        state['scale'] = _scale_value(kwargs['global_scale'])
        state['scale_supplied'] = kwargs['global_scale'] is not None
        if retain_inputs:
            if set(kwargs) - {'delta','base_values','global_scale','flatten_output'}:
                raise ValueError('Unexpected native composer inputs for replay')
            # Native composer reads these tensors without mutating them. Retain
            # references only, not copies of model activations or weights.
            state['replay_inputs'] = dict(kwargs)

    def activation(base, learned_delta):
        state['activations'] += 1
        if state['calls'] != 1 or state['activations'] != 1:
            raise ValueError('Unexpected SHARP mean activation lifecycle')
        means = original(base,learned_delta)
        if tuple(means.shape) != (1,3,*state['grid']):
            raise ValueError('SHARP activation and grid disagree')
        if not torch.isfinite(means).all() or not _positive(means[:,2]):
            raise ValueError('Invalid native activated means')
        state['native_z'] = _numpy(means[0,2] * state['scale'])
        if target is not None:
            means = radial_means(means,state['scale'],target)
        state['expected_z'] = _numpy(means[0,2] * state['scale'])
        return means

    hook = composer.register_forward_pre_hook(before,with_kwargs=True)
    try:
        composer._mean_activation = activation
        yield state
    except BaseException:
        state.pop('replay_inputs',{}).clear()
        raise
    finally:
        hook.remove()
        if had_instance:
            composer._mean_activation = old_instance
        else:
            delattr(composer,'_mean_activation')


class _Once:
    """The pinned predict_image calls its predictor exactly once with (image, f/W).

    Replay substitutes only this call; upstream preprocessing and unprojection
    stay identical. No monkeypatch on predictor.forward or duplicate camera math.
    """
    def __init__(self, fn, expected=None):
        self.fn=fn
        self.expected=expected
        self.signature=None
        self.calls=0

    def __call__(self, image, disparity_factor):
        self.calls+=1
        if self.calls!=1 or not isinstance(image,torch.Tensor) or not isinstance(disparity_factor,torch.Tensor):
            raise ValueError('Unexpected SHARP predictor invocation')
        if not _positive(disparity_factor) or disparity_factor.shape!=(1,):
            raise ValueError('Invalid SHARP disparity factor')
        signature=(tuple(image.shape),image.dtype,image.device,disparity_factor.detach().clone())
        if self.expected is not None:
            if signature[:3]!=self.expected[:3] or not torch.equal(signature[3],self.expected[3]):
                raise ValueError('SHARP replay preprocessing/camera mismatch')
        self.signature=signature
        return self.fn(image,disparity_factor)

    def verify(self):
        if self.calls!=1 or self.signature is None:
            raise ValueError('SHARP predictor was not invoked exactly once')


def _retained_bytes(values):
    """Unique retained tensor storage bytes (not a measured VRAM peak)."""
    seen=set()
    def walk(v):
        if isinstance(v,torch.Tensor):
            storage=v.untyped_storage(); key=(v.device,storage.data_ptr())
            if key in seen:return 0
            seen.add(key);return storage.nbytes()
        if isinstance(v,dict):return sum(map(walk,v.values()))
        if isinstance(v,(tuple,list)):return sum(map(walk,v))
        return 0
    return walk(values)


def _observed_xyz(gaussians, state):
    if state['calls'] != 1 or state['activations'] != 1 or 'expected_z' not in state:
        raise ValueError('Native composer not observed exactly once')
    grid = state['grid']
    xyz = _numpy(gaussians.mean_vectors)
    if xyz.shape != (1,math.prod(grid),3):
        raise ValueError('Unexpected flattened Gaussian layout')
    xyz = xyz[0].reshape(*grid,3)
    if not np.isfinite(xyz).all() or not (xyz[...,2]>0).all():
        raise ValueError('Invalid camera-space Gaussian coordinates')
    err = np.abs(xyz[...,2]/state['expected_z']-1)
    if float(err.max()) > Z_RTOL:
        raise ValueError('Native composer scale/flattening/camera-Z contract mismatch')
    return xyz,float(err.max())


def _prior_error(xyz, prior, focal):
    """Nearest pixel at each projected layer-0 center; proxy, not visibility."""
    h,w = prior.shape
    x,y,z = np.moveaxis(xyz[0],-1,0)
    u = focal*x/z+w/2
    v = focal*y/z+h/2
    inside = (u>=0)&(u<w)&(v>=0)&(v<h)
    i = np.clip(np.floor(u[inside]).astype(np.int64),0,w-1)
    j = np.clip(np.floor(v[inside]).astype(np.int64),0,h-1)
    ref = prior[j,i]; good = np.isfinite(ref)&(ref>0)
    err = np.abs(np.log(z[inside][good]/ref[good]))
    return dict(matched=int(good.sum()),total=int(z.size),absolute_log_depth_error=_quantiles(err),
                role='nearest projected layer-0 center proxy; no visibility or metric truth claim')



def fixed_prior_pairs(native_xyz, prior, focal):
    """One fixed native layer-0 centre per valid prior pixel, no visibility claim."""
    h,w=prior.shape
    a=native_xyz[0].reshape(-1,3).astype(np.float64)
    u=focal*a[:,0]/a[:,2]+w/2
    v=focal*a[:,1]/a[:,2]+h/2
    rows=np.flatnonzero((u>=0)&(u<w)&(v>=0)&(v<h))
    i=np.floor(u[rows]).astype(np.int64); j=np.floor(v[rows]).astype(np.int64)
    ref=prior[j,i].astype(np.float64)
    valid=np.isfinite(ref)&(ref>1e-3)
    rows,i,j,ref=rows[valid],i[valid],j[valid],ref[valid]
    pixels=j*w+i
    offset=(u[rows]-i-.5)**2+(v[rows]-j-.5)**2
    order=np.lexsort((rows,offset,pixels))
    selected=order[np.r_[True,pixels[order][1:]!=pixels[order][:-1]]] if order.size else order
    rows,ref,pixels=rows[selected],ref[selected],pixels[selected]
    valid_pixels=int(np.count_nonzero(np.isfinite(prior)&(prior>1e-3)))
    return rows,pixels,ref,valid_pixels


def _paired_prior_audit(native_xyz, corrected_xyz, prior, focal, *, pairs=None):
    """Fixed-support spatial proxy, not visible-surface observations."""
    rows,_,ref,valid_pixels=fixed_prior_pairs(native_xyz,prior,focal) if pairs is None else pairs
    a=native_xyz[0].reshape(-1,3).astype(np.float64)
    b=corrected_xyz[0].reshape(-1,3).astype(np.float64)
    result=dict(role='fixed native projected layer-0 centre proxy; not visible-surface evidence',
        matched_unique_pixels=int(rows.size),valid_prior_pixels=valid_pixels,
        prior_pixel_coverage=float(rows.size/valid_pixels) if valid_pixels else 0.,
        native=None,scale_only=None,corrected=None,shape_comparison='insufficient_support',
        minimum_matched_pixels_for_comparison=128)
    if rows.size<128:
        return result
    # Fit a robust similarity scale to the paired samples, not their histograms.
    residual=np.log(a[rows,2])-np.log(ref)
    log_scale=-float(np.median(residual))
    candidate=np.log(b[rows,2])-np.log(ref)
    def errors(e):
        return dict(signed_log_error=_quantiles(e),absolute_log_error=_quantiles(np.abs(e)))
    baseline=residual+log_scale
    m=float(np.median(np.abs(candidate))); m0=float(np.median(np.abs(baseline)))
    p95=float(np.percentile(np.abs(candidate),95)); p950=float(np.percentile(np.abs(baseline),95))
    # Numerical comparison only, not a reconstruction-quality threshold.
    tol=1e-5
    if m>m0+tol or p95>p950+tol:
        comparison='worse_than_scale_only_on_at_least_one_statistic'
    elif m<m0-tol or p95<p950-tol:
        comparison='better_than_scale_only_on_proxy'
    else:
        comparison='no_material_proxy_difference'
    result.update(native=errors(residual),scale_only=dict(scale=float(np.exp(log_scale)),**errors(baseline)),
        corrected=errors(candidate),shape_comparison=comparison)
    return result


def _fit_target(native, prior, curve, slope, build_curve):
    valid = np.isfinite(prior)&(prior>1e-3)
    if int(valid.sum()) < 128:
        raise ValueError('Insufficient finite positive depth samples for metric grade')
    # Do not silently interpret the largest real DP2 depth as an EXR sky sentinel.
    clean = np.where(valid,prior,np.nan).astype(np.float32)
    q = np.percentile(native,[5,50,95]); d = np.percentile(prior[valid],[5,50,95])
    if q[2]/q[0] < 1.0001 or d[2]/d[0] < 1.0001:
        # A degenerate histogram cannot determine a shape correction. Preserve
        # native relief and apply only a median scale, explicitly reported.
        ratio = float(d[1]/q[1]); f = lambda x: np.asarray(x)*ratio
        method = 'degenerate_distribution_uniform_median'
    else:
        f = build_curve(native,clean,grade_curve=curve,grade_source='percentile',
                        grade_min_slope=slope,sky_abs_max=float('inf'))
        method = 'distribution_grade'
    target = np.asarray(f(native),dtype=np.float32)
    if target.shape != native.shape or not np.isfinite(target).all() or not (target>0).all():
        raise ValueError('Invalid metric grade curve output')
    # Dimensionless slope: 1 is a uniform scale; 0 is axial flattening.
    lo,hi=float(native.min()),float(native.max())
    if hi>lo*(1+1e-6):
        x=np.geomspace(lo,hi,1025); y=np.asarray(f(x),dtype=np.float64)
        if not np.isfinite(y).all() or not (y>0).all():
            raise ValueError('Invalid grade slope samples')
        log_slope=np.diff(np.log(y))/np.diff(np.log(x))
        if float(log_slope.min()) < -1e-6:
            raise ValueError('Non-monotone grade would invert depth order')
        slopes=_quantiles(log_slope); flat=float(np.mean(log_slope<.05))
    else:
        slopes=None; flat=None
    return target,dict(method=method,valid_prior_pixels=int(valid.sum()),
        log_slope=slopes,log_interval_fraction_below_0_05=flat,
        radial_scale=_quantiles(target/native),
        warning='Distribution match is not spatial correspondence; slope is sampled, not a full Jacobian certificate')


@torch.inference_mode()
def predict_metric_grade(predictor, image, focal, prior, device, grade_curve, grade_min_slope,
                         report, *, predict=None, build_curve=None, native_callback=None):
    """One neural inference, two native composer/unprojection passes.

    The optional predict callable must use the pinned predict_image contract:
    call its predictor argument exactly once with image tensor and disparity.
    No geometry algorithm or acceptance threshold is changed.
    """
    if predict is None:
        from sharp.cli.predict import predict_image as predict
    if build_curve is None:
        from sharp_ext.depth_grade import build_grade_curve as build_curve
    report.update(schema=SCHEMA,status='failed',method='native_composer_metric_grade',
                  applied_correction=None,downstream_scale_correction='none',
                  geometry_validation='normalization_and_radial_mean_checks_only',stage='preflight')
    prior=np.asarray(prior,dtype=np.float32)
    if prior.ndim!=2 or prior.shape!=image.shape[:2] or not math.isfinite(focal) or focal<=0:
        raise ValueError('Metric grade camera/depth mismatch')
    composer=predictor.gaussian_composer
    # Upstream composer swaps change _mean_activation semantics. We require a
    # fresh native predictor, never an externally installed composer.
    if predict.__module__.startswith('sharp.'):
        from sharp.models.composer import GaussianComposer
        if type(composer) is not GaussianComposer:
            raise ValueError('Expected unmodified native SHARP GaussianComposer')
    report['stage']='native'
    native_forward=_Once(predictor)
    started=time.perf_counter()
    with _capture(composer,retain_inputs=True) as first:
        native_g=predict(native_forward,image,focal,device)
    replay_inputs=first.pop('replay_inputs',{})
    try:
        native_forward.verify()
        report.update(neural_forward_calls=1,composer_replay_calls=0,
            native_predict_wall_seconds=time.perf_counter()-started,
            retained_composer_tensor_storage_bytes=_retained_bytes(replay_inputs))
        report.update(native_global_scale=first.get('scale'),native_scale_supplied=first.get('scale_supplied'),
            focal_over_width=float(focal/image.shape[1]),grid_lhw=list(first.get('grid',())),layout='LHW')
        native_xyz,native_err=_observed_xyz(native_g,first)
        report.update(native_camera_z_max_relative_error=native_err,native_prior_error=_prior_error(native_xyz,prior,focal))
        native_sizes=_numpy(native_g.singular_values)
        if not np.isfinite(native_sizes).all() or not (native_sizes>0).all():
            raise ValueError('Invalid native Gaussian sizes')
        if native_callback is not None:
            native_callback(native_g,report)
        del native_g
        report['stage']='fit_metric_grade'
        target,fit=_fit_target(native_xyz[0,...,2],prior,grade_curve,grade_min_slope,build_curve)
        report['grade']=fit
        report['stage']='corrected'
        # Same native delta/base/scale; no second encoder or Gaussian predictor.
        def recompose(_image,_disparity):
            return composer(**replay_inputs)
        replay=_Once(recompose,expected=native_forward.signature)
        started=time.perf_counter()
        with _capture(composer,target) as second:
            graded_g=predict(replay,image,focal,device)
        replay.verify()
        report.update(composer_replay_calls=1,replay_predict_wall_seconds=time.perf_counter()-started)
    finally:
        replay_inputs.clear()
    report['corrected_global_scale']=second.get('scale')
    if second.get('grid')!=first['grid'] or not math.isclose(second['scale'],first['scale'],rel_tol=Z_RTOL):
        raise ValueError('SHARP normalization or grid changed between passes')
    xyz,zerr=_observed_xyz(graded_g,second)
    target_error=float(np.max(np.abs(xyz[0,...,2]/target-1)))
    repeat_error=float(np.max(np.abs(second['native_z']/first['native_z']-1)))
    rays=xyz[...,:2]/xyz[...,2,None]; native_rays=native_xyz[...,:2]/native_xyz[...,2,None]
    drift=np.linalg.norm(rays-native_rays,axis=-1)*focal
    layer_ratio=xyz[...,2]/xyz[:1,...,2]
    old_ratio=native_xyz[...,2]/native_xyz[:1,...,2]
    layer_error=float(np.max(np.abs(layer_ratio/old_ratio-1)))
    # A sign change in layer gaps can be harmless at numerical ties; report
    # it separately, using a relative tolerance in native layer-ratio space.
    crossed=int(np.count_nonzero(((layer_ratio-1)*(old_ratio-1)<0)&(np.abs(old_ratio-1)>Z_RTOL)))
    sizes=_numpy(graded_g.singular_values); q=_numpy(graded_g.quaternions)
    valid_cov=(sizes.shape==native_sizes.shape and np.isfinite(sizes).all() and (sizes>0).all()
               and q.shape==(*sizes.shape[:-1],4) and np.isfinite(q).all()
               and np.max(np.abs(np.linalg.norm(q,axis=-1)-1))<.005)
    report.update(corrected_camera_z_max_relative_error=zerr,target_z_max_relative_error=target_error,
        repeated_native_z_max_relative_error=repeat_error,ray_drift_px=_quantiles(drift),
        layer_ratio_max_relative_error=layer_error,layer_order_crossings=crossed,
        finite_positive_scales_and_unit_quaternions=bool(valid_cov),
        gaussian_axis_size_ratio=_quantiles(sizes/native_sizes) if valid_cov else None,
        corrected_prior_error=_prior_error(xyz,prior,focal),
        limits=dict(z_relative=Z_RTOL,ray_drift_px=RAY_PIXEL_LIMIT),
        covariance_transport='native SHARP size activation; not full deformation Jacobian',
        independent_geometry_validation_required=True)
    if target_error>Z_RTOL or repeat_error>Z_RTOL or float(drift.max())>RAY_PIXEL_LIMIT or layer_error>Z_RTOL or crossed or not valid_cov:
        raise ValueError('Corrected metric grade failed native geometry contract; no candidate published')
    paired=_paired_prior_audit(native_xyz,xyz,prior,focal)
    flags=[]
    if fit['log_interval_fraction_below_0_05'] is not None and fit['log_interval_fraction_below_0_05']>0:
        flags.append('sampled_grade_has_near_flat_depth_intervals')
    if paired['shape_comparison']=='worse_than_scale_only_on_at_least_one_statistic':
        flags.append('grade_worse_than_uniform_scale_on_spatial_proxy')
    if paired['shape_comparison']=='insufficient_support':
        flags.append('insufficient_spatial_proxy_support')
    report.update(paired_prior_audit=paired,geometry_risk_flags=flags,
                  reconstruction_quality_status='unqualified',
                  status='passed',stage='complete',applied_correction=1.0)
    return graded_g

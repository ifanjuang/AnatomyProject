"""Resolve focal on the upright input raster; retain the effective model camera.
The current native predictors consume a centered scalar focal, not arbitrary K.
"""
import math
from camera import to_pixels


def resolve_focal(shape, value=0., unit='px', sensor_width_mm=None, metadata=None):
    h,w=shape
    if min(h,w)<=0: raise ValueError('Invalid source dimensions')
    v=float(value)
    if not math.isfinite(v) or v<0: raise ValueError('Invalid focal length')
    if unit not in ('px','mm35','mm','hfov','vfov','dfov'):
        raise ValueError('Unsupported focal unit')
    if sensor_width_mm is not None and unit!='mm':
        raise ValueError('Sensor width is only used with physical mm')
    if v==0:
        if unit!='px' or sensor_width_mm is not None:
            raise ValueError('Auto focal requires --focal 0 in pixels')
        if metadata is None or metadata==0: return None,'dp2_estimated'
        f=float(metadata)
        if not math.isfinite(f) or f<=0: raise ValueError('Invalid metadata focal')
        return f,'metadata'
    if unit=='mm':
        if sensor_width_mm is None or not math.isfinite(sensor_width_mm) or sensor_width_mm<=0:
            raise ValueError('Physical focal requires positive active sensor width (upright image)')
        f=v*w/sensor_width_mm
    else:
        f=to_pixels(v,'mm' if unit=='mm35' else unit,w,h)
    if not math.isfinite(f) or f<=0: raise ValueError('Invalid resolved focal')
    return f,'manual_'+unit


def frame_camera(native_shape, processed_shape, processed_focal, source, *, lens_mode='corrected', distortion='0,0,0,0,0'):
    from camera_contract import intrinsics,resize_crop
    h,w=native_shape; ph,pw=processed_shape
    if min(h,w,ph,pw)<=0: raise ValueError('Invalid camera grid')
    sx,sy=pw/w,ph/h
    f=float(processed_focal)
    native=intrinsics(f/sx,(h,w))
    transformed=resize_crop(native,sx,sy)
    effective=intrinsics(f,(ph,pw))
    return dict(schema_version=1,axes='x_right_y_down_z_forward',pixel_centers='integer',
                focal_source=source,metric_scale_independent=True,
                lens_mode=lens_mode,distortion=distortion,
                native_hw=[h,w],processed_hw=[ph,pw],
                grid_transform=[[sx,0,(sx-1)/2],[0,sy,(sy-1)/2],[0,0,1]],
                native_intrinsics_assumed=native.tolist(),
                grid_transformed_intrinsics=transformed.tolist(),
                effective_model_intrinsics=effective.tolist(),
                intrinsics_status='centered_scalar_assumption',
                relative_fy_difference=float(sy/sx-1))


def require_temporal_camera(shape, focal, reference_shape, reference_focal):
    if tuple(shape)!=tuple(reference_shape):
        raise ValueError('Temporal mode requires identical native frame dimensions')
    if focal is not None and (reference_focal is None or not math.isclose(focal,reference_focal,rel_tol=1e-4,abs_tol=1e-3)):
        raise ValueError('Temporal focal changes or inconsistent metadata; use independent mode or lock focal manually')

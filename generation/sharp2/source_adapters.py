"""Explicit native-output adapters; never infer metric scale from a tensor shape.
Canonical SAPIENS scale follows Transformers v5.25.0, not arbitrary exporters.
Depth Pro 2 inverse-depth normalization follows Apple's documented API.
"""
import math
import numpy as np


def as_numpy(value):
    if hasattr(value, 'detach'):
        value = value.detach().float().cpu().numpy()
    return np.asarray(value)


def positive_scalar(value, name):
    a=as_numpy(value)
    if a.size!=1 or a.dtype.kind not in 'fiu':
        raise ValueError(f'{name} must be a scalar number')
    v=float(a.item())
    if not math.isfinite(v) or v<=0: raise ValueError(f'Invalid {name}')
    return v


def grid_scalar(value, shape, name):
    a=as_numpy(value)
    if a.dtype.kind!='f': raise ValueError(f'{name} must be floating point')
    # Strip only leading batch/channel axes, not a spatial dimension of size 1.
    while a.ndim>2 and a.shape[0]==1: a=a[0]
    if a.shape!=tuple(shape): raise ValueError(f'{name} raster mismatch')
    return a.astype(np.float32,copy=False)


def dp2_inverse_to_z(inverse, focal_px, image_width):
    """Apple DP2 normalized inverse: f / (image_width * Z).
    image_width is the API image width, not an arbitrary network tensor width.
    Nonpositive/nonfinite inverse is unknown; zero (sky) is not finite Z.
    """
    f=positive_scalar(focal_px,'focal'); w=positive_scalar(image_width,'image width')
    if w!=int(w): raise ValueError('image width must be integral')
    a=as_numpy(inverse)
    if a.dtype.kind!='f': raise ValueError('inverse depth must be floating point')
    valid=np.isfinite(a)&(a>0)
    with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
        z=np.divide(f/w,a,out=np.full(a.shape,np.nan,np.float64),where=valid).astype(np.float32)
    z[~np.isfinite(z)|(z<=0)]=np.nan
    return z


def dp2_prediction(pred, shape, requested_focal=None):
    """Engine API adapter. The already metric depth is never inverted again."""
    values=[positive_scalar(pred[k],k) for k in ('focallength_px','focal_length_px') if k in pred]
    if not values: raise ValueError('DP2 output focal missing')
    f=values[0]
    if any(not math.isclose(f,v,rel_tol=1e-6,abs_tol=1e-3) for v in values):
        raise ValueError('Conflicting DP2 output focal aliases')
    if requested_focal is not None:
        requested_focal=positive_scalar(requested_focal,'requested focal')
        if not math.isclose(f,requested_focal,rel_tol=1e-6,abs_tol=1e-3):
            raise RuntimeError(f'DP2 focal contract violated: requested {requested_focal:.6f}px, returned {f:.6f}px')
    z=grid_scalar(pred['depth'],shape,'DP2 metric depth')
    valid=np.isfinite(z)&(z>0)
    if not valid.any(): raise ValueError('No valid DP2 depth samples')
    return z,f,dict(adapter='depth_pro_2.infer',representation='camera_z_m',scale_status='model_estimated',output_hw=list(shape),valid_fraction=float(valid.mean()),focal_px=f)


def sapiens_input_contract(data):
    """Return metres/unit and provenance for explicit legacy or HF-native NPZ.
    Native tensors must already have a declared spatial mapping, axes and mask.
    Canonical scale is the divisor from HF output.scales, not a multiplier.
    """
    convention=str(data['convention'].item())
    if convention=='camera_xyz_explicit':
        if 'pointmap_stage' in data or 'predicted_scale' in data:
            raise ValueError('Ambiguous legacy pointmap scale metadata')
        s=positive_scalar(data['metres_per_unit'],'metres per unit')
        return s,dict(adapter='explicit_xyz',scale_status='declared_metric_conversion',metres_per_unit=s)
    if convention!='sapiens2_hf_xyz_explicit': raise ValueError('Explicit camera XYZ required')
    if 'metres_per_unit' in data: raise ValueError('Native SAPIENS scale must not also specify metres_per_unit')
    stage=str(data['pointmap_stage'].item())
    model=str(data['model_id'].item()); rev=str(data['model_revision'].item())
    if not model.strip() or not rev.strip(): raise ValueError('SAPIENS model identity required')
    if stage=='canonical':
        s=positive_scalar(data['predicted_scale'],'predicted scale')
        factor=1/s
        if not math.isfinite(factor): raise ValueError('Invalid scale divisor')
    elif stage=='metric_postprocessed':
        if 'predicted_scale' in data: raise ValueError('Scale already applied; do not supply predicted_scale')
        s=None; factor=1.
    else: raise ValueError('Unknown SAPIENS pointmap stage')
    extra={}
    if 'processor_version' in data:
        version=str(data['processor_version'].item())
        if not version.strip(): raise ValueError('Empty processor version')
        extra['processor_version']=version
    if 'raw_inference_hw' in data:
        hw=np.asarray(data['raw_inference_hw'])
        if hw.shape!=(2,) or hw.dtype.kind not in 'iu' or np.any(hw<=0): raise ValueError('Invalid inference raster metadata')
        extra['raw_inference_hw']=hw.tolist()
    if 'upstream_scale_divisor_applied' in data:
        if stage!='metric_postprocessed': raise ValueError('Applied scale only valid for postprocessed points')
        extra['upstream_scale_divisor_applied']=positive_scalar(data['upstream_scale_divisor_applied'],'applied scale')
    return factor,dict(adapter='sapiens2_transformers_v5.25_contract',model_id=model,model_revision=rev,pointmap_stage=stage,predicted_scale_divisor=s,metres_per_unit=factor,scale_status='model_estimated',native_hw=list(data['points'].shape[:2]),projection_required=True,**extra)


def marigold_normals(prediction, uncertainty, shape):
    n=as_numpy(prediction)
    if n.dtype.kind!='f' or n.shape!=(*shape,3): raise ValueError('Unexpected normal output shape')
    n=n.astype(np.float32,copy=False)*np.array([1,-1,-1],np.float32)
    u=as_numpy(uncertainty)
    # Diffusers may return H,W,1. Do not squeeze spatial singleton dimensions.
    if u.shape==(*shape,1): u=u[...,0]
    u=grid_scalar(u,shape,'normal uncertainty')
    length=np.linalg.norm(n,axis=-1)
    valid=np.isfinite(n).all(-1)&np.isfinite(length)&(np.abs(length-1)<=.05)
    n=np.divide(n,length[...,None],out=np.zeros_like(n),where=valid[...,None]); n[~valid]=np.nan
    u=np.where(valid&np.isfinite(u)&(u>=0),u,np.nan)
    return n,u


def moge3_prediction(pred, shape, *, model_id, model_revision, metric_checkpoint=False,
                     max_reprojection_px=.25, chunk=65536):
    """Offline boundary for pinned MoGe-3 ``infer`` (unbatched, force_projection=True).

    Input intrinsics use normalized corner-origin UV; StableSplat uses integer
    pixel centers. The final depth is already metric for a metric checkpoint.
    Caller must attest the checkpoint is metric. Native validity is not a
    confidence probability. Do not substitute this camera for the reference.
    Checks every admitted pixel in bounded chunks; no model import required.
    """
    from camera_contract import intrinsics
    if metric_checkpoint is not True:
        raise ValueError('MoGe-3 metric checkpoint attestation required')
    if not all(isinstance(s,str) and s.strip() for s in (model_id,model_revision)):
        raise ValueError('MoGe-3 model identity required')
    if len(shape)!=2 or any(type(v) is not int or v<1 for v in shape):
        raise ValueError('Invalid native MoGe-3 shape')
    if type(chunk) is not int or not 1<=chunk<=65536 or not math.isfinite(max_reprojection_px) or not 0<max_reprojection_px<=.5:
        raise ValueError('Invalid MoGe-3 verification budget')
    shape=tuple(shape); h,w=shape
    def native_array(value):
        return np.asarray(value.detach().cpu().numpy() if hasattr(value,'detach') else value)
    depth=native_array(pred['depth']); points=native_array(pred['points']); mask=native_array(pred['mask'])
    if depth.shape!=shape or points.shape!=(*shape,3) or mask.shape!=shape or depth.dtype.kind!='f' or points.dtype.kind!='f' or mask.dtype.kind!='b':
        raise ValueError('Expected native unbatched MoGe-3 depth, points and boolean mask')
    nk=intrinsics(native_array(pred['intrinsics']))
    k=intrinsics(np.array([[w,0,-.5],[0,h,-.5],[0,0,1.]])@nk)
    z=depth.astype(np.float32,copy=True)
    valid=mask.copy()
    count=int(valid.sum())
    if not count: raise ValueError('No valid MoGe-3 samples')
    m=valid.reshape(-1)
    peak=0.
    for start in range(0,h*w,chunk):
        stop=min(start+chunk,h*w)
        idx=np.flatnonzero(m[start:stop])+start
        if not len(idx):continue
        row,col=np.divmod(idx,w)
        xyz=points[row,col].astype(np.float64); zz=z[row,col].astype(np.float64)
        if not np.isfinite(xyz).all() or not np.isfinite(zz).all() or np.any(zz<=0) or np.any(xyz[:,2]<=0):
            raise ValueError('Invalid depth or point in MoGe-3 support')
        if not np.allclose(xyz[:,2],zz,rtol=2e-5,atol=1e-7):
            raise ValueError('MoGe-3 depth/point Z mismatch')
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            proj=xyz@k.T
            xy=proj[:,:2]/proj[:,2:]
            err=np.linalg.norm(xy-np.stack((col,row),axis=-1),axis=1)
        if not np.isfinite(err).all() or np.any(err>max_reprojection_px):
            raise ValueError('MoGe-3 native pointmap reprojection mismatch')
        peak=max(peak,float(err.max()))
    z[~valid]=np.nan
    return z,k,valid,dict(adapter='moge3_infer_native_v1',model_id=model_id,model_revision=model_revision,
        representation='camera_z_m',scale_status='model_estimated_metric_checkpoint_attested',
        native_hw=[h,w],valid_fraction=count/(h*w),native_intrinsics=k.tolist(),
        normalized_intrinsics=nk.tolist(),max_reprojection_px=peak,verified_pixels=count,
        reference_camera_applied=False,metric_validated=False,mask_is_confidence=False)

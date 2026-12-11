"""Read-only facial prediction adapters. Never publishes geometry or replaces K.
Inputs are operator-associated external artifacts, not proof of model execution.
"""
import argparse
import json
import math
import re
from pathlib import Path
import numpy as np
from PIL import Image
from camera_contract import intrinsics, resize_crop
from metric_integrity import digest
from hd_context import load as load_context

RDF_BLOB = '4a265c1f24c9e50cbfd6c3ae8e8e650b690a70fd'
P3DMM_BLOB = '2f03830e36336bd866f027f73cd08df86fa70cd6'


def _sha(s, length=64):
    if not isinstance(s,str) or not re.fullmatch('[0-9a-f]{%d}' % length,s):
        raise ValueError('invalid revision or digest')
    return s


def _scalar(a, integer=False):
    a=np.asarray(a)
    if a.size!=1 or a.dtype.kind not in ('iu' if integer else 'fiu'):
        raise ValueError('invalid scalar')
    v=a.item()
    if not np.isfinite(v): raise ValueError('nonfinite scalar')
    return int(v) if integer else float(v)


def _vector(a, size):
    a=np.asarray(a)
    if a.shape not in ((size,), (1,size)) or a.dtype.kind!='f' or not np.isfinite(a).all():
        raise ValueError('invalid parameter vector')
    return a.reshape(size).copy()


def read_realdenseface(path, image_hw):
    """Preserve opaque native x; do not infer FLAME pose from its dimension."""
    with np.load(path,allow_pickle=False) as d:
        h,w=(_scalar(d[k],True) for k in ('image_height','image_width'))
        if (h,w)!=tuple(image_hw): raise ValueError('estimator image raster mismatch')
        n=_scalar(d['num_expressions'],True)
        if n not in (50,100): raise ValueError('unsupported expression dimension')
        fov=np.asarray(d['camera_fov_y'])
        if fov.size!=1 or fov.dtype.kind!='f': raise ValueError('invalid FOV')
        fy=float(fov.item())
        if not (np.isnan(fy) or (np.isfinite(fy) and 0<fy<180)):
            raise ValueError('invalid FOV')
        # Upstream rotation parameterization is not replay-qualified. Preserve raw.
        rot=np.asarray(d['camera_rot']); pos=np.asarray(d['camera_pos'])
        if rot.shape not in ((3,), (3,3)) or rot.dtype.kind!='f' or not np.isfinite(rot).all():
            raise ValueError('invalid raw camera rotation')
        pos=_vector(pos,3)
        fields=dict(identity=_vector(d['identity'],300),x=_vector(d['x'],n+18),
                    camera_rot_raw=rot.copy(),camera_pos_raw=pos)
    return fields,dict(native_fov_y_deg=None if np.isnan(fy) else fy,
                       num_expressions=n,parameter_layout='realdenseface_opaque_x',
                       source_frame='unqualified_native_estimator',
                       camera_replayed=False,metric_depth=False)


def vertical_fov(K, height):
    """Pinhole vertical angle between outer raster edges, including off-center cy."""
    k=intrinsics(K)
    if height<1: raise ValueError('invalid height')
    return math.degrees(math.atan((height-.5-k[1,2])/k[1,1])-math.atan((-.5-k[1,2])/k[1,1]))


def crop_transform(source_hw, crop_xywh, output_hw=(512,512)):
    """Explicit crop then resize, integer pixel centers; padding allowed, masked later."""
    h,w=source_hw; oh,ow=output_hw
    if min(h,w,oh,ow)<1: raise ValueError('invalid raster')
    x,y,cw,ch=np.asarray(crop_xywh,dtype=float)
    if not np.isfinite([x,y,cw,ch]).all() or min(cw,ch)<=0:
        raise ValueError('invalid crop')
    if not all(v==int(v) for v in (x,y,cw,ch)):
        raise ValueError('crop must be integer; affine preprocessing not supported')
    return resize_crop(np.eye(3),ow/cw,oh/ch,x,y)


def _png(path, mode):
    with Image.open(path) as im:
        if im.format!='PNG' or im.mode!=mode or im.size!=(512,512):
            raise ValueError('expected 512x512 lossless PNG '+mode)
        return np.asarray(im).copy()


def read_pixel3dmm(uv_path, normal_path, mask_path, source_hw, crop_xywh):
    """Decode the *saved* PNG convention of the inspected upstream script.

    UV PNG = (signed prediction+1)/2; not verified as template UV [0,1].
    Saved normals already have the upstream channel remap applied. Do not apply twice.
    Caller mask is explicit evidence; zeros or saturated values do not encode validity.
    """
    uv=_png(uv_path,'RGB'); rgb=_png(normal_path,'RGB'); mask=_png(mask_path,'L')
    if not np.isin(mask,[0,255]).all(): raise ValueError('binary support mask required')
    a=crop_transform(source_hw,crop_xywh)
    yy,xx=np.indices((512,512),dtype=float)
    native=np.stack((xx,yy,np.ones_like(xx)),axis=-1)@np.linalg.inv(a).T
    h,w=source_hw
    # Require mapped pixel centers to lie within source, excluding padding.
    support=(mask==255)&(native[...,0]>=0)&(native[...,0]<=w-1)&(native[...,1]>=0)&(native[...,1]<=h-1)
    normal=rgb.astype(np.float32)/127.5-1
    length=np.linalg.norm(normal,axis=-1)
    # Quantized normalized normals deviate from unit length by <~.014.
    normal_valid=support&(np.abs(length-1)<=.025)
    normal=np.divide(normal,length[...,None],out=np.zeros_like(normal),where=normal_valid[...,None])
    normal[~normal_valid]=np.nan
    signed=uv[...,:2].astype(np.float32)/127.5-1
    signed[~support]=np.nan
    fields=dict(uv_prediction_signed=signed,normal_flame_encoded_frame=normal,
                uv_support=support,normal_support=normal_valid,source_to_prediction=a,
                uv_png_raw=uv,normal_png_raw=rgb)
    return fields,dict(source_frame='flame_export_frame_unqualified',
                       uv_convention='signed_network_prediction_not_template_uv',
                       normal_convention='decoded_saved_png_no_second_axis_remap',
                       quantized_uint8=True,source_to_prediction=a.tolist(),
                       crop_xywh=list(map(int,crop_xywh)),
                       uv_supported=int(support.sum()),normal_supported=int(normal_valid.sum()),
                       normal_camera_qualified=False)


def run(context, output, backend, revision, checkpoint_sha256, template_sha256, artifacts,
        crop_xywh=None):
    context=Path(context).resolve(strict=True); out=Path(output).resolve()
    if out.exists() or out.is_relative_to(context): raise ValueError('new output outside context required')
    revision=_sha(revision,40); checkpoint_sha256=_sha(checkpoint_sha256); template_sha256=_sha(template_sha256)
    context_sha=digest(context/'context.json')
    r,image,k=load_context(context); h,w=r['target_hw']; k=intrinsics(k)
    job=Path(r['job']).resolve()
    if out==job or out.is_relative_to(job): raise ValueError('output must be outside producer job')
    sources=[context/'context.json',image]+[Path(p).resolve(strict=True) for p in artifacts]
    hashes={str(p):digest(p) for p in sources}
    if hashes[str(context/'context.json')]!=context_sha or hashes[str(image)]!=r['rgb_sha256']:
        raise ValueError('context changed during verification')
    if backend=='realdenseface' and len(artifacts)==1 and crop_xywh is None:
        fields,detail=read_realdenseface(sources[2],(h,w)); blob=RDF_BLOB
        reference_fov=vertical_fov(k,h)
        native_fov=detail['native_fov_y_deg']
        detail.update(sharp2_vertical_fov_deg=reference_fov,
                      fov_delta_deg=None if native_fov is None else native_fov-reference_fov,
                      outside_reviewed_release_default_search=not 20<=reference_fov<=60)
        # Diagnostic only: a difference is not proof of an erroneous camera.
    elif backend=='pixel3dmm' and len(artifacts)==3 and crop_xywh is not None:
        fields,detail=read_pixel3dmm(*sources[2:],(h,w),crop_xywh); blob=P3DMM_BLOB
        detail['sharp2_K_prediction']=(fields['source_to_prediction']@k).tolist()
    else: raise ValueError('unsupported backend or artifact arguments')
    if any(digest(p)!=s for p,s in hashes.items()): raise ValueError('source changed during import')
    report=dict(schema='sharp2.facial_evidence/1',status='diagnostic_only',backend=backend,
                declared_revision=revision,reviewed_export_blob=blob,
                declared_checkpoint_sha256=checkpoint_sha256,declared_template_sha256=template_sha256,
                source_sha256=hashes,context_rgb_sha256=r['rgb_sha256'],source_hw=[h,w],
                sharp2_K=k.tolist(),association='operator_declared_not_inference_attested',
                geometry_published=False,camera_replaced=False,identity_qualified=False,
                normal_camera_qualified=False,**{key:value for key,value in detail.items() if key!='normal_camera_qualified'})
    # Exclusive publication; no overwrite of a previous run or source.
    with out.open('xb') as f:
        try:
            np.savez_compressed(f,**fields,report_json=np.array(json.dumps(report,allow_nan=False)))
        except BaseException:
            f.close(); out.unlink(); raise
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('context');p.add_argument('--output',required=True)
    p.add_argument('--backend',choices=['realdenseface','pixel3dmm'],required=True)
    p.add_argument('--revision',required=True);p.add_argument('--checkpoint-sha256',required=True);p.add_argument('--template-sha256',required=True)
    p.add_argument('--artifacts',nargs='+',required=True,help='RDF NPZ, or Pixel3DMM UV PNG, normal PNG, binary mask PNG')
    p.add_argument('--crop-xywh',nargs=4,type=int)
    a=p.parse_args();print(json.dumps(run(a.context,a.output,a.backend,a.revision,a.checkpoint_sha256,a.template_sha256,a.artifacts,a.crop_xywh),indent=2,allow_nan=False))

if __name__=='__main__': main()

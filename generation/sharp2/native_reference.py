"""Opt-in immutable, uncalibrated ML-SHARP reference for A/B qualification."""
from pathlib import Path
import json
import math
import re
import numpy as np
from enhanced_ply import inspect
from ply_audit import audit, read_vertices, REQUIRED
from metric_integrity import digest
from metric_artifacts import atomic_manifest


class NativeReferenceAuditError(ValueError):
    """Rejected reference; diagnostics never authorize publication."""


def _field_failures(ply):
    """Per-field counts only, detached from the rejected temporary file."""
    v,_=read_vertices(ply,mmap=False)
    result={}
    for key in (*REQUIRED,*(n for n in v.dtype.names if n.startswith('f_rest_'))):
        counts=dict(nan=0,posinf=0,neginf=0)
        first=[]
        for start in range(0,len(v),65536):
            a=v[key][start:start+65536]
            counts['nan']+=int(np.isnan(a).sum())
            counts['posinf']+=int(np.isposinf(a).sum())
            counts['neginf']+=int(np.isneginf(a).sum())
            if len(first)<8:
                first.extend((start+np.flatnonzero(~np.isfinite(a))[:8-len(first)]).tolist())
        if any(counts.values()):result[key]=dict(**counts,first_rows=first)
    return result


def _tensor_diagnostics(gaussians):
    """Inspect raw producer tensors only on failure; never alter them."""
    result={}
    for name in ('mean_vectors','singular_values','quaternions','colors','opacities'):
        value=getattr(gaussians,name,None)
        if value is None:continue
        try:
            if hasattr(value,'detach'):value=value.detach().float().cpu().numpy()
            a=np.asarray(value);finite=np.isfinite(a);good=a[finite]
            result[name]=dict(shape=list(a.shape),nonfinite=int((~finite).sum()),
                              min=float(good.min()) if good.size else None,
                              max=float(good.max()) if good.size else None)
            if name=='opacities':
                result[name].update(zero=int((a==0).sum()),one=int((a==1).sum()),
                                    outside_unit_interval=int(((a<0)|(a>1)).sum()))
        except Exception as exc:
            result[name]={'diagnostic_error':str(exc)}
    return result


def _check(ply, focal, hw, grid):
    if len(grid)!=3 or any(type(n) is not int or n<=0 for n in grid):
        raise ValueError('Invalid native LHW grid')
    v,_=inspect(ply,focal,hw[1],hw[0],mmap=False)
    if len(v)!=math.prod(grid):raise ValueError('Native reference grid count mismatch')
    del v
    result=audit(ply,mmap=False)
    if result['status']!='passed':
        try:result['nonfinite_fields']=_field_failures(ply)
        except Exception as exc:result['field_diagnostic_error']=str(exc)
        raise NativeReferenceAuditError('Native reference PLY audit failed: '+json.dumps(result,allow_nan=False))


def publish(job, frame, gaussians, focal, hw, report, writer):
    """Publish the native PLY and sidecar, never replace an existing reference."""
    job=Path(job)
    if not re.fullmatch(r'\d{6,}',frame):raise ValueError('Invalid native frame name')
    folder=job/'native_reference';folder.mkdir(exist_ok=True)
    dest=folder/(frame+'.ply');meta=folder/(frame+'.json');tmp=folder/(frame+'.partial.ply')
    if any(p.exists() for p in (dest,meta,tmp)):raise FileExistsError('Native reference already exists')
    grid=report['grid_lhw']; hw=list(map(int,hw))
    image=job/'cache'/(frame+'.png');depth=job/'cache'/(frame+'.npz')
    source=dict(image=digest(image),depth_cache=digest(depth))
    try:
        encoding=None
        # The production SHARP object has torch opacity tensors. Existing
        # array-based custom writers retain their own strict export contract.
        if hasattr(gaussians,'opacities'):
            from sharp_ply_encoding import save
            encoding=save(writer,gaussians,focal,tuple(hw),tmp)
        else:writer(gaussians,focal,tuple(hw),tmp)
        try:_check(tmp,focal,hw,grid)
        except NativeReferenceAuditError as exc:
            # Include producer-side data to distinguish encoding saturation from
            # invalid model geometry. Do not retain or publish a rejected PLY.
            raise NativeReferenceAuditError(str(exc)+'; native tensors: '+json.dumps(_tensor_diagnostics(gaussians),allow_nan=False)) from None
        record=dict(schema='sharp2.native_reference/1',role='native_sharp_uncalibrated',
                    layout='LHW',grid_lhw=grid,camera_z='native estimated metric',
                    focal_px=float(focal),image_hw=hw,global_scale=report['native_global_scale'],
                    metric_scale_applied=1.,requires_independent_validation=True,
                    source_sha256=source,ply_sha256=digest(tmp))
        if encoding is not None:record['opacity_encoding']=encoding
        tmp.rename(dest)
        try:atomic_manifest(meta,record)
        except BaseException:dest.unlink(missing_ok=True);raise
    finally:tmp.unlink(missing_ok=True)
    report['native_reference']=dict(ply=dest.relative_to(job).as_posix(),manifest=meta.relative_to(job).as_posix(),sha256=record['ply_sha256'])
    return record


def verify(job,frame):
    job=Path(job)
    if not re.fullmatch(r'\d{6,}',frame):raise ValueError('Invalid native frame name')
    folder=job/'native_reference';ply=folder/(frame+'.ply')
    r=json.loads((folder/(frame+'.json')).read_text(encoding='utf-8'))
    if r['schema']!='sharp2.native_reference/1' or r['role']!='native_sharp_uncalibrated' or r['layout']!='LHW' or r['metric_scale_applied']!=1.:raise ValueError('Invalid native reference manifest')
    if r['ply_sha256']!=digest(ply) or r['source_sha256']!=dict(image=digest(job/'cache'/(frame+'.png')),depth_cache=digest(job/'cache'/(frame+'.npz'))):raise ValueError('Native reference integrity mismatch')
    _check(ply,r['focal_px'],r['image_hw'],r['grid_lhw'])
    return r

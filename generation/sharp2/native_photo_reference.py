"""Subject-only native photographic reference, independent of SHARP.
Geometry may be interpolated from a calibrated HD evidence grid, never from RGB.
The original rectified RGB grid is sampled at integer pixels without resizing.
No merge, background insertion, or novel-view fidelity claim.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from camera_contract import intrinsics, resize_crop
from direct_anatomy import build, export, valid_depth
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from subject_density_guard import load_guard, SubjectGuard


def audit_rgb_samples(data, rgb):
    uv=np.asarray(data['uv']); rgb=np.asarray(rgb); h,w=rgb.shape[:2]
    if rgb.shape!=(h,w,3) or rgb.dtype!=np.uint8 or uv.ndim!=2 or uv.shape[1]!=2 or not np.issubdtype(uv.dtype,np.integer) or (uv<0).any() or (uv[:,0]>=w).any() or (uv[:,1]>=h).any():
        raise ValueError('invalid native RGB samples')
    if not np.array_equal(data['rgb'],rgb[uv[:,1],uv[:,0]]):
        raise ValueError('Gaussian RGB differs from source pixel')
    return dict(sample_count=len(uv),exact_rgb_samples=len(uv),rgb_resampled=False,composite_rgb_validated=False)


def native_surface(z,alpha,core,rgb,K_source,K_native,*,max_points,device='cpu'):
    """Strict inverse-Z interpolation; no extrapolation or RGB-induced geometry."""
    import torch
    from geometry_sampler import GeometrySampler
    z=np.asarray(z,dtype=np.float32); alpha=np.asarray(alpha,dtype=np.float32); core=np.asarray(core)
    rgb=np.asarray(rgb); h,w=rgb.shape[:2]; sh,sw=z.shape
    if core.dtype!=bool or core.shape!=z.shape or rgb.shape!=(h,w,3) or rgb.dtype!=np.uint8 or h<sh or w<sw or type(max_points)!=int or max_points<1:
        raise ValueError('invalid native surface contract')
    K_source,K_native=intrinsics(K_source),intrinsics(K_native)
    A=resize_crop(np.eye(3),sw/w,sh/h)
    # Scalar focal rounding is permitted only to the same tolerance as HD context.
    expected=A@K_native
    if not np.allclose(expected[0],K_source[0],rtol=1e-8,atol=1e-6) or not np.allclose(expected[:2,2],K_source[:2,2],atol=1e-6,rtol=0) or abs(expected[1,1]/K_source[1,1]-1)>.002:
        raise ValueError('native RGB and geometry camera mismatch')
    source_valid=valid_depth(z,alpha)&core
    # Binary foreground support: every active interpolation corner must be trusted.
    # Invalid depth must remain unknown, including at the subject silhouette.
    t=lambda v:torch.as_tensor(v,dtype=torch.float32,device=device)
    sampler=GeometrySampler(t(z),A[:2],alpha=t(source_valid),jump=.035)
    q=sampler.raster((h,w)); depth=q['depth'].cpu().numpy(); safe=q['valid'].cpu().numpy(); del q,sampler
    if not safe.any():raise ValueError('no trusted native surface')
    if int(safe.sum())>max_points:raise ValueError('native pixel budget exceeded; increase explicit max_points or use HD adaptive reference')
    # Only the admitted subject surface is present, never a densified background.
    data,stats=build(depth,safe.astype(np.float32),rgb,K_native,stride=1,max_points=max_points,jump=.035)
    # Protect finite footprints, not merely centers. Use the same conservative guard.
    guard=SubjectGuard(safe.astype(np.float32)); keep=guard.safe(data,K_native)
    if not keep.any():raise ValueError('no protected native pixel footprints')
    data={k:v[keep] for k,v in data.items()}
    audit=audit_rgb_samples(data,rgb)
    stats.update(native_hw=[h,w],geometry_grid_hw=[sh,sw],interpolated_geometry=(h,w)!=(sh,sw),
                 geometry_sampling='strict_inverse_z',source_core_valid_pixels=int(source_valid.sum()),
                 trusted_native_pixels=int(safe.sum()),protected_footprint_rejected=int((~keep).sum()),
                 exported_subject_gaussians=len(data['uv']),gaussians=len(data['uv']),
                 unsampled_trusted_native_pixels=int(safe.sum())-len(data['uv']),
                 background_gaussians_added=0,**audit)
    return data,stats


def run(context,raw,subject_mask,output,*,max_points,device='cpu'):
    from sapiens_guidance import prepare
    from audit_pointmap_camera import audit
    context,raw,subject_mask,out=map(lambda p:Path(p).resolve(),(context,raw,subject_mask,output))
    r,image,K=load(context); job=Path(r['job']).resolve(); shape=tuple(r['target_hw']); nh,nw=r['native_hw']; frame=r['frame']
    native=job/'cache'/f'{frame}.native.png' if tuple(r['native_hw'])!=tuple(r['processed_hw']) else job/'cache'/f'{frame}.png'
    native_hash=digest(native)
    if r['source_sha256'].get(str(native))!=native_hash:raise ValueError('native RGB source seal mismatch')
    paths={'context':context/'context.json','grid_rgb':image,'native_rgb':native,'raw':raw,'subject_mask':subject_mask}
    hashes={k:digest(v) for k,v in paths.items()}
    guard=load_guard(subject_mask,raw,image_sha256=hashes['grid_rgb'],context_sha256=hashes['context'],shape=shape)
    if out.exists() or any(out==p or out.is_relative_to(p) for p in (job,context)):raise ValueError('new report directory outside producer/context required')
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.native_photo_reference/1',status='incomplete',input_sha256=hashes,geometry_published=False,metric_validated=False,independent_view_validated=False,background_gaussians_added=0)
    try:
        cam=audit(raw,image,float(K[0,0]));atomic_manifest(out/'camera.json',cam)
        if not cam['reprojection']['accepted']:report['status']='camera_rejected';return report
        prep=out/'prepared.npz';prepare(raw,image,prep,reference_K=K,device=device)
        with np.load(prep,allow_pickle=False) as d:
            if json.loads(str(d['source_contract'].item())).get('adapter')!='sapiens2_transformers_v5.25_contract':raise ValueError('explicit Sapiens source required')
            z,alpha=d['depth'],d['alpha']
        with Image.open(native) as im:rgb=np.asarray(im.convert('RGB'))
        if rgb.shape!=(nh,nw,3):raise ValueError('native RGB shape mismatch')
        data,stats=native_surface(z,alpha,guard.core,rgb,K,r['native_K'],max_points=max_points,device=device)
        export(out/'surface.ply',data)
        np.savez_compressed(out/'samples.npz',uv=data['uv'],rgb=data['rgb'],normal=data['normal'])
        if hashes!={k:digest(v) for k,v in paths.items()}:raise ValueError('native source changed during export')
        report.update(status='diagnostic_complete',native_K=r['native_K'],stats=stats,ply_sha256=digest(out/'surface.ply'),samples_sha256=digest(out/'samples.npz'),color_encoding='sRGB_SH0',note='Native rectified source pixels; geometry can be interpolated. No background, no SHARP merge, no claim of pixel-exact rendered color.')
        return report
    except Exception as e:report.update(status='failed',error=str(e));raise
    finally:atomic_manifest(out/'report.json',report)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('context');p.add_argument('raw');p.add_argument('--subject-mask',required=True);p.add_argument('--output',required=True);p.add_argument('--max-points',type=int,required=True);p.add_argument('--device',choices=('cpu','cuda'),default='cpu');a=p.parse_args();print(json.dumps(run(a.context,a.raw,a.subject_mask,a.output,max_points=a.max_points,device=a.device),indent=2,allow_nan=False))

"""Export native RGB projective texture metadata and a subject-only PLY fallback.
Consumes the sealed HD context and aligned Sapiens pointmap; no SHARP mutation.
"""
import argparse
import json
from pathlib import Path
import shutil
import numpy as np
from PIL import Image
from direct_anatomy import build,export,valid_depth
from subject_density_guard import load_guard
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from photo_uv import mappings,native_support


def run(context,raw,subject_mask,output,*,normals=None,dp2=None,stride=4,max_points=2_000_000,device='cpu'):
    from sapiens_guidance import prepare
    from audit_pointmap_camera import audit
    from normal_input import load_aligned_normals
    context,raw,subject_mask,out=map(lambda p:Path(p).resolve(),(context,raw,subject_mask,output))
    r,image,K=load(context);job=Path(r['job']).resolve();shape=tuple(r['target_hw']);nh,nw=r['native_hw'];frame=r['frame']
    native=job/'cache'/f'{frame}.native.png' if tuple(r['native_hw'])!=tuple(r['processed_hw']) else job/'cache'/f'{frame}.png'
    paths=dict(context=context/'context.json',grid_rgb=image,native_rgb=native,raw=raw,subject_mask=subject_mask)
    if normals is not None:paths['normals']=Path(normals).resolve(strict=True)
    if dp2 is not None:
        if normals is None:raise ValueError('DP2 fusion requires aligned normals')
        paths['dp2']=Path(dp2).resolve(strict=True)
    hashes={k:digest(v) for k,v in paths.items()}
    if r['source_sha256'].get(str(native))!=hashes['native_rgb']:raise ValueError('native RGB source seal mismatch')
    guard=load_guard(subject_mask,raw,image_sha256=hashes['grid_rgb'],context_sha256=hashes['context'],shape=shape)
    if out.exists() or any(out==p or out.is_relative_to(p) for p in (job,context)):raise ValueError('new report directory outside producer/context required')
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.photo_uv/1',status='incomplete',input_sha256=hashes,geometry_published=False,metric_validated=False,independent_view_validated=False,background_gaussians_added=0)
    try:
        cam=audit(raw,image,float(K[0,0]));atomic_manifest(out/'camera.json',cam)
        if not cam['reprojection']['accepted']:report['status']='camera_rejected';return report
        prep=out/'prepared.npz';prepare(raw,image,prep,reference_K=K,device=device)
        with np.load(prep,allow_pickle=False) as d:
            if json.loads(str(d['source_contract'].item())).get('adapter')!='sapiens2_transformers_v5.25_contract':raise ValueError('explicit Sapiens source required')
            z,alpha=d['depth'],d['alpha']
        with Image.open(native) as im:rgb=np.asarray(im.convert('RGB'))
        with Image.open(image) as im:grid=np.asarray(im.convert('RGB'))
        if rgb.shape!=(nh,nw,3):raise ValueError('native photo grid mismatch')
        n=None
        if normals is not None:
            with np.load(paths['normals'],allow_pickle=False) as d:
                if str(d['context_sha256'].item())!=hashes['context'] or not np.allclose(d['reference_intrinsics'],K,rtol=1e-8,atol=1e-6):raise ValueError('normal camera mismatch')
            n,_,report['normal_source']=load_aligned_normals(paths['normals'],image,shape)
        if dp2 is not None:
            import torch
            from anatomy_normal_fusion import integrate
            with np.load(paths['dp2'],allow_pickle=False) as d:
                if str(d['context_sha256'].item())!=hashes['context'] or str(d['image_sha256'].item())!=hashes['grid_rgb'] or str(d['representation'].item())!='camera_z_m' or not np.allclose(d['reference_intrinsics'],K,rtol=1e-8,atol=1e-6):raise ValueError('DP2 HD camera/RGB contract mismatch')
                dp=d['depth'];f=float(d['focal_px'].item())
            if dp.shape!=shape or dp.dtype.kind!='f' or not np.isclose(f,K[0,0],rtol=1e-6,atol=1e-3):raise ValueError('DP2 HD raster/focal mismatch')
            t=lambda v:torch.as_tensor(v,dtype=torch.float32,device=device)
            maps,report['geometry_fusion']=integrate(t(dp),t(z),t(np.where(guard.core,alpha,0)),t(K),t(n))
            z=maps['hybrid'].cpu().numpy()
            report['geometry_fusion']['diagnostic_only']=True
        core=guard.core&valid_depth(z,alpha)
        data,stats=build(z,np.where(core,alpha,0),grid,K,stride=stride,max_points=max_points,support=core)
        keep=guard.safe(data,K)
        if not keep.any():raise ValueError('no protected texture primitives')
        data={k:v[keep] for k,v in data.items()}
        m=mappings(data,K,shape,(nh,nw));e=m['affine_probe_error_px'];ns=native_support(z,core,m['grid_from_photo'],(nh,nw))
        if not ns.any():raise ValueError('empty native texture support')
        fields=dict(depth=z.astype(np.float32),core=core,native_core=ns)
        if n is not None:fields['normals_camera']=np.where(core[...,None],n,np.nan)
        # Preserve native rectified RGB bytes, not a resampled atlas.
        shutil.copyfile(native,out/'photo.png')
        if digest(out/'photo.png')!=hashes['native_rgb']:raise ValueError('native photo copy mismatch')
        export(out/'surface.ply',data)
        np.savez_compressed(out/'photo_uv.npz',**m,source_uv_integer=data['uv'],source_row=np.flatnonzero(keep),schema='sharp2.photo_uv.rows/1')
        np.savez_compressed(out/'support.npz',**fields)
        if hashes!={k:digest(v) for k,v in paths.items()}:raise ValueError('source changed during export')
        report.update(status='diagnostic_complete',geometry_grid_hw=list(shape),photo_hw=[nh,nw],geometry_K=K.tolist(),photo_K=m['photo_K'].tolist(),physical_native_K=r['native_K'],
            axes='x_right_y_down_z_forward',uv='normalized top-left pixel centers; no vertical flip',local_st='tangent standard deviations; frame columns U,V,N',
            photo_color='native rectified sRGB PNG, exact source bytes',normal_storage='aligned camera XYZ vectors; local conversion at sampling; not canonical UV atlas' if normals is not None else 'absent',
            mode='exact projective reference; affine candidate only',affine_probe_sigma=3.5,affine_probe_error_px=dict(median=float(np.median(e)),p95=float(np.quantile(e,.95)),max=float(e.max()),fraction_le_quarter_px=float(np.mean(e<=.25))),
            stats=dict(**{k:v for k,v in stats.items() if k!='gaussians'},gaussians=len(e),protected_footprint_rejected=int((~keep).sum()),native_supported_texels=int(ns.sum())),
            files={name:digest(out/name) for name in ('surface.ply','photo.png','photo_uv.npz','support.npz')},
            note='Independent visible subject only; no SHARP composition, no canonical MHR UV, no validated novel-view texture, no production renderer.')
        return report
    except Exception as e:report.update(status='failed',error=str(e));raise
    finally:atomic_manifest(out/'report.json',report)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('context');p.add_argument('raw');p.add_argument('--subject-mask',required=True);p.add_argument('--output',required=True);p.add_argument('--normals');p.add_argument('--dp2');p.add_argument('--stride',type=int,default=4);p.add_argument('--max-points',type=int,default=2_000_000);p.add_argument('--device',choices=('cpu','cuda'),default='cpu');a=p.parse_args();print(json.dumps(run(a.context,a.raw,a.subject_mask,a.output,normals=a.normals,dp2=a.dp2,stride=a.stride,max_points=a.max_points,device=a.device),indent=2,allow_nan=False))

"""Offline qualification, NOT a runtime physics cache.
Explicit input provenance and pixel conventions; no in-place geometry changes.
Run from tools/unreal/physics with the existing sphysics environment installed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import numpy as np

ROLES = ('image','geometry','proxy','proxy_meta','alignment','alignment_meta','surface','surface_meta')
STATUS = ('invalid','projection','no_observation','low_evidence','observed_distance','shell',
          'semantic','no_face','ray_miss','anatomy','body_offset','normal','body')


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def read_manifest(path):
    path=Path(path).resolve(); m=read_json(path)
    if m.get('schema')!='gs.qualify_input.v1' or set(m['files'])!=set(ROLES):
        raise ValueError('Unsupported input manifest or missing roles')
    if m.get('geometry_kind') not in ('ply','native_npz') or m.get('source_pixel_center') not in (0.,.5):
        raise ValueError('Explicit geometry kind and pixel convention required')
    if m.get('camera_local_meters') is not True:
        raise ValueError('Explicit OpenCV camera-local metric convention required')
    paths={}; hashes={}
    for key in ROLES:
        item=m['files'][key]; p=(path.parent/item['path']).resolve()
        actual=digest(p)
        if actual!=item['sha256']:
            raise ValueError('Input hash mismatch: '+key)
        paths[key]=p; hashes[key]=actual
    if m.get('shared_source_image_sha256')!=hashes['image']:
        raise ValueError('Explicit shared source-image declaration required')
    return m,paths,hashes


def grid_intrinsics(K,source_hw,raster_hw):
    """Integer pixel-center convention, endpoint mapping used by Sapiens."""
    H,W=source_hw; h,w=raster_hw
    if not all(isinstance(v,(int,np.integer)) and not isinstance(v,bool) and v>=2 for v in (H,W,h,w)):
        raise ValueError('Invalid source/raster dimensions')
    k=np.array(K,dtype=float,copy=True)
    if k.shape!=(3,3) or not np.isfinite(k).all():
        raise ValueError('Invalid camera matrix')
    return np.diag([(w-1)/(W-1),(h-1)/(H-1),1.])@k


def target_raster(surface,raster_hw,K,lock,body_labels,*,max_grid_error_px):
    """Sparse observed XYZ -> depth/confidence/semantic groups; no hole filling."""
    h,w=raster_hw; xy=np.asarray(surface['source_grid_xy']); p=np.asarray(surface['vertices'],float)
    labels=np.asarray(surface['semantic_label']); c=np.asarray(surface['geometry_confidence'],float); a=np.asarray(surface['alpha'],float)
    n=len(p)
    if (p.shape!=(n,3) or xy.shape!=(n,2) or xy.dtype.kind not in 'iu' or labels.shape!=(n,) or labels.dtype.kind not in 'iu'
        or c.shape!=(n,) or a.shape!=(n,) or not np.isfinite(c).all() or not np.isfinite(a).all()
        or np.any((c<0)|(c>1)) or np.any((a<0)|(a>1)) or np.any(xy<0) or np.any(xy[:,0]>=w) or np.any(xy[:,1]>=h)
        or not np.isfinite(lock) or lock<=0 or not np.isfinite(max_grid_error_px) or max_grid_error_px<=0):
        raise ValueError('Invalid observed surface or scale')
    if len(np.unique(xy[:,1].astype(np.int64)*w+xy[:,0]))!=n:
        raise ValueError('Duplicate surface pixel')
    good=np.isfinite(p).all(axis=1)&(p[:,2]>0)&np.isin(labels,list(body_labels))
    with np.errstate(divide='ignore',invalid='ignore'):
        uv=p[:,:2]/p[:,2,None]*np.diag(K)[:2]+K[:2,2]
    good &= np.linalg.norm(uv-xy,axis=1)<=max_grid_error_px
    x,y=xy[good].T; depth=np.full((h,w),np.nan); confidence=np.zeros((h,w)); groups=np.zeros((h,w),np.int32)
    depth[y,x]=p[good,2]*lock; confidence[y,x]=np.minimum(c[good],a[good]); groups[y,x]=labels[good]
    return depth,confidence,groups


def diagnostic_arrays(result,body,faces,*,max_offset_m,min_confidence):
    from surface_bridge import compile_surface
    # Production Result exposes compact codes. Retain the old debug/test contract.
    if hasattr(result,'status_code'):
        code=np.asarray(result.status_code)
        if code.dtype!=np.uint8 or code.ndim!=1: raise ValueError('Invalid status array')
    else:
        status=np.asarray(result.status)
        code=np.full(len(status),255,np.uint8)
        for i,name in enumerate(STATUS): code[status==name]=i
    if np.any(code>=len(STATUS)): raise ValueError('Unknown correspondence status')
    n=len(code)
    chosen=np.flatnonzero(code==STATUS.index('body')); admitted=np.zeros(n,bool)
    if len(chosen):
        binding=compile_surface(body,faces,result.centers_m[chosen],result.face_ids[chosen],
            result.barycentric[chosen],result.confidence[chosen],max_offset_m=max_offset_m,min_confidence=min_confidence)
        admitted[chosen]=binding.owners>=0
    ids=np.where(admitted,result.face_ids,-1).astype(np.int64)
    return dict(status_code=code,admitted=admitted,face_ids=ids,
        barycentric=np.where(admitted[:,None],result.barycentric,0).astype(np.float32),
        confidence=np.where(admitted,result.confidence,0).astype(np.float32))


def center_preview(centers,K,hw,arrays):
    """Nearest projected center per raster pixel, NOT a Gaussian rendering."""
    h,w=hw; p=np.asarray(centers,float); z=p[:,2]
    with np.errstate(divide='ignore',invalid='ignore'):
        uv=p[:,:2]/z[:,None]*np.diag(K)[:2]+K[:2,2]
    good=np.isfinite(uv).all(axis=1)&np.isfinite(z)&(z>0)&(uv>=0).all(axis=1)&(uv<=np.array([w-1,h-1])).all(axis=1)
    j=np.flatnonzero(good); x,y=np.rint(uv[j]).astype(np.int64).T; pix=y*w+x
    depth=np.full(h*w,np.inf); np.minimum.at(depth,pix,z[j])
    closest=z[j]==depth[pix]; owner=np.full(h*w,len(p),np.int64)
    np.minimum.at(owner,pix[closest],j[closest]); occupied=owner<len(p); ids=owner[occupied]
    rgb=np.zeros((h*w,3),np.uint8); rgb[occupied]=[190,80,65]
    pixels=np.flatnonzero(occupied)
    rgb[pixels[arrays['status_code'][ids]==STATUS.index('shell')]]=[230,175,70]
    rgb[pixels[arrays['admitted'][ids]]]=[35,185,120]
    return rgb.reshape(h,w,3)


def json_safe(obj):
    if isinstance(obj,dict): return {str(k):json_safe(v) for k,v in obj.items()}
    if isinstance(obj,(list,tuple)): return [json_safe(v) for v in obj]
    if isinstance(obj,(float,np.floating)): return float(obj) if np.isfinite(obj) else None
    if isinstance(obj,np.integer): return int(obj)
    return obj


def load_geometry(m,p,hw):
    import torch
    from gs_input import geometry,load_ply
    if m['geometry_kind']=='ply':
        g=load_ply(p,K=m.get('camera_K'),source_hw=hw,camera_local_meters=True)
    else:
        with np.load(p,allow_pickle=False) as a:
            if tuple(a['source_hw'])!=tuple(hw): raise ValueError('Native image size mismatch')
            g=geometry(*(torch.from_numpy(a[k]) for k in ('means','quats','scales','opacities')),a['K'],hw)
    if g.source_hw!=tuple(hw): raise ValueError('Geometry/image size mismatch')
    if m.get('camera_K') is not None:
        declared=np.asarray(m['camera_K'],float)
        if declared.shape!=(3,3) or not np.allclose(declared,g.K.cpu().numpy(),rtol=1e-6,atol=1e-5):
            raise ValueError('Explicit and native intrinsics disagree')
    return g


def run(manifest,out,*,rasterize=None,log=None):
    from PIL import Image
    import torch
    from depth_refinement import pixel_intrinsics,render_refined,refined_decode
    from depth_evidence import calibration_inputs
    from gs_calibration import calibrate
    from gs_correspondence import associate_proxy
    from sphysics.workers.physics_proxy import BODY_LABELS
    out=Path(out)
    if out.exists() or out.is_symlink(): raise FileExistsError(out)
    t0=time.perf_counter(); last=t0; timings={}; gpu_stats={}; gpu_active=False
    def emit(event,**fields):
        if log is not None: log(dict(event=event,elapsed_s=time.perf_counter()-t0,**fields))
    def checkpoint(name):
        nonlocal last
        now=time.perf_counter(); timings[name]=now-last; last=now
        fields={}
        if gpu_active:
            fields=dict(allocated_bytes=torch.cuda.memory_allocated(),reserved_bytes=torch.cuda.memory_reserved(),
                        peak_allocated_bytes=torch.cuda.max_memory_allocated(),peak_reserved_bytes=torch.cuda.max_memory_reserved())
            gpu_stats[name]=fields
        emit('stage',stage=name,duration_s=timings[name],**fields)
    emit('start',manifest=str(manifest),output=str(out),numpy=np.__version__,torch=str(torch.__version__),torch_cuda=torch.version.cuda)
    m,p,hashes=read_manifest(manifest)
    checkpoint('input_hash_validation')
    with Image.open(p['image']) as image:
        if image.getexif().get(274,1)!=1: raise ValueError('Normalize EXIF orientation before qualification')
        hw=(image.height,image.width)
    pm,am,sm=(read_json(p[k]) for k in ('proxy_meta','alignment_meta','surface_meta'))
    if (pm.get('schema')!='sphysics.physics_proxy.v1' or am.get('schema')!='sphysics.geometry_alignment.v1'
        or sm.get('schema')!='sphysics.surface_mesh.v1' or tuple(am['source_size_hw'])!=hw):
        raise ValueError('Archive schema or image size mismatch')
    rhw=tuple(sm['raster_size_hw']); h,w=rhw; lock=float(pm['scale']['global_scale_factor'])
    policy=m['policy']; clip=tuple(policy['clip_m']); window=tuple(policy['window_m']); cuts=tuple(policy.get('cuts_m',()))
    g=load_geometry(m,p['geometry'],hw)
    checkpoint('geometry_decode')
    z=g.means[:,2]
    if bool(((z>0)&(g.opacities>0)&((z<clip[0])|(z>clip[1]))).any()):
        raise ValueError('Clipping excludes positive-Z contributing centers')
    K0=pixel_intrinsics(g.K.cpu().numpy(),m['source_pixel_center'],0)
    with np.load(p['proxy'],allow_pickle=False) as proxy, np.load(p['alignment'],allow_pickle=False) as alignment, np.load(p['surface'],allow_pickle=False) as surface:
        K1=alignment['pointmap_intrinsics']; C0=grid_intrinsics(K0,hw,rhw); C1=grid_intrinsics(K1,hw,rhw)
        target,conf,groups=target_raster(surface,rhw,C1,lock,BODY_LABELS,max_grid_error_px=policy['max_grid_error_px'])
        device='cpu' if rasterize is not None else 'cuda'
        if device=='cuda':
            if not torch.cuda.is_available(): raise RuntimeError('CUDA required for actual gsplat qualification')
            import importlib.metadata
            torch.cuda.reset_peak_memory_stats()
            gpu_active=True
            free,total=torch.cuda.mem_get_info()
            emit('cuda',device=torch.cuda.get_device_name(),gsplat=importlib.metadata.version('gsplat'),
                 free_bytes=free,total_bytes=total)
        checkpoint('target_preparation')
        features,alpha=render_refined(*(v.to(device) for v in (g.means,g.quats,g.scales,g.opacities)),torch.as_tensor(C0,device=device,dtype=torch.float32),w,h,clip=clip,window=window,source_pixel_center=0,cuts=cuts,rasterize=rasterize)
        checkpoint('render_and_readback')
        evidence=refined_decode(features,alpha,window,cuts,**policy.get('depth',{}))
        del features,alpha
        source,confidence=calibration_inputs(evidence,conf)
        checkpoint('depth_evidence')
        fit=calibrate(source,target,C0,C1,confidence,groups,**policy['calibration'])
        checkpoint('calibration')
        report=dict(schema='gs.qualify_report.v1',accepted=bool(fit.accepted),mode=fit.mode,
            calibration=fit.reports,source_image_hw=hw,raster_hw=rhw,source_K=K0.tolist(),target_K=K1.tolist(),
            input_sha256=hashes,source_identity='caller_declared_not_proven',policy=policy,
            geometry_kind=m['geometry_kind'],target_scale_lock=lock,
            gaussian_count=len(g.means),depth_admitted=int(evidence.valid.sum()),
            calibration_pixels=int((confidence>0).sum()),runtime_cache=False,
            renderer='mock' if rasterize is not None else 'gsplat',binding_count=0)
        arrays=None
        if fit.accepted:
            result=associate_proxy(g.means.cpu().numpy(),K0,hw,fit.scale,fit.rotation,fit.translation,
                proxy,pm,alignment,am,surface,sm,**policy['correspondence'])
            checkpoint('correspondence')
            arrays=diagnostic_arrays(result,proxy['body_surface'],proxy['body_faces'],
                max_offset_m=policy['correspondence']['max_offset_m'],min_confidence=policy['correspondence'].get('min_confidence',.7))
            checkpoint('surface_binding')
            report.update(scale=fit.scale,rotation=fit.rotation.tolist(),translation_m=fit.translation.tolist(),
                          correspondence_counts=result.counts(),status_codes=dict(enumerate(STATUS)),binding_count=int(arrays['admitted'].sum()))
    # Detect ordinary changes during a run. Inputs must be immutable during qualification.
    if any(digest(p[k])!=hashes[k] for k in ROLES): raise ValueError('Inputs changed during qualification')
    checkpoint('input_hash_revalidation')
    out.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(out/'depth_diagnostics.npz',mean_m=evidence.mean_m,std_m=evidence.std_m,
        thickness_std_m=evidence.thickness_std_m,combined_std_m=evidence.combined_std_m,
        alpha=evidence.alpha,valid=evidence.valid,outside_fraction=evidence.outside_fraction,
        target_m=target,calibration_confidence=confidence,semantic_group=groups)
    if arrays is not None:
        np.savez_compressed(out/'binding_diagnostics.npz',**arrays)
        Image.fromarray(center_preview(g.means.cpu().numpy(),C0,rhw,arrays)).save(out/'binding_preview.png')
        report['preview']='nearest projected center only; green=admitted, amber=shell, red=rejected, black=no center'
    report['output_sha256']={f.name:digest(f) for f in out.iterdir() if f.suffix in ('.npz','.png')}
    checkpoint('diagnostic_export')
    report['stage_timings_s']=timings
    report['cuda_memory_by_stage']=gpu_stats
    report['elapsed_s']=time.perf_counter()-t0
    report['surface_bindings_present']=report['binding_count']>0
    report['versions']={'numpy':np.__version__,'torch':str(torch.__version__)}
    # Report is the completion marker, not a .gsphys manifest.
    temp=out/'report.tmp'; temp.write_text(json.dumps(json_safe(report),indent=2,allow_nan=False),encoding='utf-8'); temp.replace(out/'report.json')
    emit('complete',accepted=report['accepted'],binding_count=report['binding_count'])
    return report


def main():
    import traceback
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest'); parser.add_argument('output')
    parser.add_argument('--log',help='New JSONL log file, outside the new output directory')
    args=parser.parse_args()
    stream=None
    def logger(record):
        line=json.dumps(json_safe(record),allow_nan=False)
        print(line,flush=True)
        if stream is not None:
            stream.write(line+'\\n'); stream.flush()
    try:
        if args.log:
            stream=Path(args.log).open('x',encoding='utf-8')
        result=run(args.manifest,args.output,log=logger)
        return 0 if result['accepted'] else 2
    except Exception as exc:
        logger(dict(event='error',type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
        return 1
    finally:
        if stream is not None: stream.close()


if __name__=='__main__':
    raise SystemExit(main())

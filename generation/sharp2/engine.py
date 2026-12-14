"""Standalone SHARP HD experimental engine; run in isolated environment."""
import argparse, json, math, re, time, logging, uuid, subprocess, sys, shutil
from pipeline import Cache
from camera import focal_metadata
from camera_resolver import resolve_focal, frame_camera, require_temporal_camera
from optics import rectify, coefficients
from depth_report import grade_options, collapse_check
log=logging.getLogger("sharp2")
from pathlib import Path

IMAGES={'.png','.jpg','.jpeg','.tif','.tiff','.webp','.bmp','.heic'}
VIDEOS={'.mp4','.mov','.mkv','.avi','.webm','.m4v'}
def kind(p):
    p=Path(p)
    if p.is_dir(): return 'sequence'
    if p.suffix.lower() in IMAGES: return 'image'
    if p.suffix.lower() in VIDEOS: return 'video'
    raise ValueError('Unsupported input')
def indices(start,end,step):
    if start<0 or step<1 or end<start: raise ValueError('Invalid frame range')
    return range(start,end+1,step)
def frames(p, *, ignore_focal_metadata=False):
    import numpy as np
    from PIL import Image
    from media_io import upright_frame, upright_rgb
    k=kind(p)
    if k=='video':
        import av
        with av.open(str(p)) as c:
            for i,f in enumerate(c.decode(video=0)):
                yield i, float(f.time) if f.time is not None else None, upright_frame(f), None
    else:
        paths=[p] if k=='image' else sorted((x for x in p.iterdir() if x.suffix.lower() in IMAGES),key=lambda x:[(0,int(s)) if s.isdigit() else (1,s.lower()) for s in re.split(r'(\d+)',x.name)])
        for i,x in enumerate(paths):
            with Image.open(x) as im:
                rgb=upright_rgb(im)
            yield i,None,rgb,None if ignore_focal_metadata else (focal_metadata(x)["focal_px"] or None)

def progress(phase,done=0,total=None,complete=False):
    print('SHARP2_PROGRESS='+json.dumps(dict(phase=phase,done=done,total=total,complete=complete),separators=(',',':')),flush=True)

def known_frame_total(p,a):
    # Container metadata can be absent or inaccurate for video. Do not invent a percentage.
    k=kind(p)
    if k=='video':return None
    count=1 if k=='image' else sum(x.is_file() and x.suffix.lower() in IMAGES for x in p.iterdir())
    end=min(count-1,a.end if a.end is not None else count-1)
    return (end-a.start)//a.step+1 if end>=a.start else None

def analysis_dimensions(h,w,max_mp):
    if not max_mp or h*w<=max_mp*1e6:return h,w
    r=math.sqrt(max_mp*1e6/(h*w)); return max(1,int(h*r)),max(1,int(w*r))

def resize_source(rgb, focal, max_mp):
    import numpy as np
    from PIL import Image
    h,w=rgb.shape[:2]; nh,nw=analysis_dimensions(h,w,max_mp)
    if (nh,nw)==(h,w):return rgb,focal
    return np.array(Image.fromarray(rgb).resize((nw,nh),Image.Resampling.LANCZOS),copy=True), focal*nw/w if focal else None

def camera_request(a):
    return dict(value=float(a.focal),unit=getattr(a,'focal_unit','px'),active_sensor_width_mm=getattr(a,'sensor_width_mm',None),ignore_focal_metadata=bool(getattr(a,'ignore_focal_metadata',False)))

def prepare_camera_frame(rgb, metadata_focal, a):
    if getattr(a,'ignore_focal_metadata',False): metadata_focal=None
    f,source=resolve_focal(rgb.shape[:2],a.focal,getattr(a,'focal_unit','px'),getattr(a,'sensor_width_mm',None),metadata_focal)
    original=rectify(rgb,f,a.lens_mode,a.distortion)
    processed, f=resize_source(original,f,a.max_mp)
    return original,processed,f,source

def scale_gaussians(g, factor):
    from dataclasses import replace
    if factor==1: return g
    fields=dict(mean_vectors=g.mean_vectors*factor,singular_values=g.singular_values*factor)
    return g._replace(**fields) if hasattr(g,'_replace') else replace(g,**fields)

def clip_gaussians(g, near, far, background=None, focal=None):
    if not near and not far and background is None: return g
    import torch
    from dataclasses import is_dataclass, replace
    xyz=g.mean_vectors
    if xyz.ndim!=3 or xyz.shape[0]!=1 or xyz.shape[-1]!=3:
        raise ValueError('Unexpected Gaussian camera-space shape')
    z=xyz[0,:,2]
    keep=torch.isfinite(z)&(z>0)&(z>=near)
    if far: keep &= z<=far
    if background is not None:
        # Camera-space projection, both layers; out-of-frame points are preserved.
        h,w=background.shape
        x,y=xyz[0,:,0],xyz[0,:,1]
        safe=z.clamp_min(1e-8)
        u=torch.round(focal*x/safe+(w-1)/2).long()
        v=torch.round(focal*y/safe+(h-1)/2).long()
        inside=(u>=0)&(u<w)&(v>=0)&(v<h)&(z>0)
        mask=torch.as_tensor(background,device=z.device,dtype=torch.bool)
        keep &= ~(inside & mask[v.clamp(0,h-1),u.clamp(0,w-1)])
    count=int(keep.sum().item())
    log.info('Distance clip Z: %d / %d Gaussians retained',count,z.numel())
    if not count: raise ValueError('Distance clip removed all Gaussians')
    names=('mean_vectors','singular_values','quaternions','colors','opacities')
    updates={}
    for name in names:
        value=getattr(g,name)
        if value.shape[:2]!=xyz.shape[:2]: raise ValueError('Unexpected Gaussian field shape: '+name)
        updates[name]=value[:,keep,...]
    if hasattr(g,'_replace'): return g._replace(**updates)
    if is_dataclass(g): return replace(g,**updates)
    return type(g)(**updates)

def apply_refinement(g,rgb,focal,a,depth=None):
    if not a.refine: return g
    from refinement import refine
    before=g.mean_vectors.shape[1]; g=refine(g,rgb,focal,depth,a.point_budget)
    log.info("Experimental HD split: %d -> %d Gaussians",before,g.mean_vectors.shape[1]); return g

def run(a):
    if getattr(a,'save_native_reference',False) and (kind(a.input)!='image' or a.quality!='enhanced' or 'PLY' not in a.formats.split(',')):
        raise ValueError('Native comparison reference requires an Enhanced still PLY')
    if a.calibration and (kind(a.input)!='image' or a.quality=='original'):
        raise ValueError('Final DP2 calibration requires a single image and Direct GS or SHARP + DP2')
    if a.calibration:
        from calibration import normalized_reference
        r=json.loads(a.calibration); normalized_reference(r['a'],r['b'],r['distance_m'])
    coefficients(a.distortion)
    if a.lens_mode=="brown" and kind(a.input)!="image": raise ValueError("Lens rectification currently supports single images only")
    if a.refine: raise ValueError("Experimental refinement disabled pending isolated GPU worker validation")
    if a.point_budget<1: raise ValueError("Invalid point budget")
    from direct_gs import check_max_stretch
    check_max_stretch(getattr(a,'max_stretch',4.),a.quality,a.sampling)
    if a.quality=='direct' and a.sampling=='surface-native' and (kind(a.input)!='image' or a.point_budget>5000000):
        raise ValueError('Native detail pilot requires a single image and point budget <= 5000000')
    if not math.isfinite(a.max_mp) or a.max_mp<0 or not math.isfinite(a.metric_scale) or a.metric_scale<=0: raise ValueError("Invalid resolution or scale")
    if not all(math.isfinite(x) and x>=0 for x in (a.near,a.far)) or (a.far and a.near>=a.far): raise ValueError('Invalid distance clip: require 0 <= near < far, or far=0')
    if a.window<1 or a.overlap<0 or (a.temporal=="buffered" and a.overlap>=a.window): raise ValueError("Invalid temporal window/overlap")
    import numpy as np
    if a.phase == "depth" or a.quality != "direct": import torch
    if a.phase != "depth" and a.quality != "direct":
        from sharp.cli.predict import predict_image, DEFAULT_MODEL_URL
        from sharp.models import PredictorParams, create_predictor
        from sharp.utils.gaussians import save_ply as upstream_save_ply
        from functools import partial
        from sharp_ply_encoding import save as save_finite_ply
        save_ply=partial(save_finite_ply,upstream_save_ply)
    from PIL import Image
    p=Path(a.input).resolve(); k=kind(p)
    if not p.exists(): raise FileNotFoundError(p)
    if a.start<0 or a.step<1 or (a.end is not None and a.end<a.start): raise ValueError('Invalid frame range')
    if not math.isfinite(a.focal) or a.focal<0: raise ValueError('Invalid focal length')
    gpu_required = a.phase == "depth" or a.quality != "direct"
    if gpu_required and not torch.cuda.is_available(): raise RuntimeError('CUDA unavailable')
    out=Path(a.job_dir) if a.job_dir else new_job(a)
    formats=set(a.formats.split(',')); allowed={'PLY','NPZ','PNG16','EXR','RGB','MAPS'}
    if not formats or formats-allowed: raise ValueError('Unsupported export: '+str(formats-allowed))
    for fmt in formats: (out/fmt).mkdir(exist_ok=True)
    cache=out/'cache'; cache.mkdir(exist_ok=True)
    if gpu_required:
        from gpu_budget import configure
        gpu_plan=configure(torch,log)
        atomic_json(out/('gpu_budget_'+a.phase+'.json'),gpu_plan)
        torch.cuda.reset_peak_memory_stats()
        log.info("Phase %s: free GPU bytes %s", a.phase, torch.cuda.mem_get_info()[0])
    if a.quality=='original':
        if a.background!='off': raise ValueError('Background removal requires Depth Pro 2')
        if formats-{'PLY','RGB'}: raise ValueError('Original mode supports PLY and RGB only')
        total=known_frame_total(p,a); progress('original',total=total); log.info('Loading SHARP')
        predictor=create_predictor(PredictorParams()); predictor.load_state_dict(torch.hub.load_state_dict_from_url(DEFAULT_MODEL_URL,map_location='cpu')); predictor.eval().to('cuda')
        records=[]
        for i,t,rgb,f in frames(p,ignore_focal_metadata=getattr(a,'ignore_focal_metadata',False)):
            if i<a.start or (a.end is not None and i>a.end) or (i-a.start)%a.step: continue
            original,rgb,f,source=prepare_camera_frame(rgb,f,a)
            if not f:
                raise ValueError('SHARP Native requires a known focal length. Supply --focal, usable EXIF/metadata, or lock a DP2-estimated focal first.')
            n=f'{i:06d}'
            if 'PLY' in formats:
                with torch.inference_mode(): g=predict_image(predictor,rgb,f,torch.device('cuda')); g=apply_refinement(g,original,f*original.shape[1]/rgb.shape[1],a); g=clip_gaussians(scale_gaussians(g,a.metric_scale),a.near,a.far); save_ply(g,f,rgb.shape[:2],out/'PLY'/(n+'.ply'))
            if 'RGB' in formats: Image.fromarray(rgb).save(out/'RGB'/(n+'.png'))
            records.append(dict(frame=i,timestamp=t,focal_px=f,name=n,focal_source='provided' if a.focal else 'metadata',camera_context={**frame_camera(original.shape[:2],rgb.shape[:2],f,source,lens_mode=a.lens_mode,distortion=a.distortion),'request':camera_request(a)})); progress('original',len(records),total)
        if not records: raise ValueError('No selected frames')
        atomic_json(out/'animation.json',dict(source=str(p),frames=records)); progress('original',len(records),len(records),True); print("SHARP2_RESULT="+str(out),flush=True); return
    if a.phase=="depth":
        from gpu_budget import depth_admission
        def admit_shape(h,w):
            try:
                record=depth_admission(a.model,h*w/1e6,gpu_plan,a.precision)
            except RuntimeError as exc:
                atomic_json(out/'gpu_admission.json',dict(status='refused',model=a.model,inference_mp=h*w/1e6,reason=str(exc)))
                raise
            atomic_json(out/'gpu_admission.json',dict(status='admitted',**record))
            log.info('DP2 memory preflight: %.2f MP, heuristic %.2f GiB, advised max %.1f MP',record['inference_mp'],record['estimated_gib'],record['advised_max_mp'])
        total=known_frame_total(p,a); progress('depth',total=total)
        if k=='image':
            info=focal_metadata(p)
            admit_shape(*analysis_dimensions(info['height'],info['width'],a.max_mp))
        log.info('Loading Depth Pro 2')
        from depth_pro_2 import create_model_and_transforms
        model,transform=create_model_and_transforms('depthpro2-'+a.model, device='cuda', precision={'auto':None,'bf16':torch.bfloat16,'fp16':torch.float16,'fp32':torch.float32}[a.precision])
        metadata=[]
        def selected(i): return i>=a.start and (a.end is None or i<=a.end) and (i-a.start)%a.step==0
        def store(i,t,rgb,pred,original,requested_focal=None,source="dp2_estimated"):
            if not selected(i): return
            from source_adapters import dp2_prediction
            d,f,depth_contract=dp2_prediction(pred,rgb.shape[:2],requested_focal)
            if requested_focal is not None: requested_focal=float(requested_focal)
            native_focal=f*original.shape[1]/rgb.shape[1]
            name=f'{i:06d}'; np.savez(cache/(name+'.npz'),depth=d,focallength_px=f); Image.fromarray(rgb).save(cache/(name+'.png'))
            if original.shape!=rgb.shape: Image.fromarray(original).save(cache/(name+'.native.png'))
            metadata.append({'frame':i,'timestamp':t,'focal_px':f,'requested_focal_px':requested_focal,'native_focal_px':native_focal,'depth_contract':depth_contract,'focal_source':'provided' if requested_focal is not None else 'dp2_estimated','camera_context':{**frame_camera(original.shape[:2],rgb.shape[:2],f,source,lens_mode=a.lens_mode,distortion=a.distortion),'request':camera_request(a)},'name':name,'width':rgb.shape[1],'height':rgb.shape[0],'native_width':original.shape[1],'native_height':original.shape[0]}); progress('depth',len(metadata),total)
        log.info('Computing depth')
        if k in ('video','sequence') and a.temporal!='independent':
            from collections import deque
            pending=deque()
            first=next(frames(p,ignore_focal_metadata=getattr(a,'ignore_focal_metadata',False)),None)
            if first is None: raise ValueError('Empty sequence')
            reference_shape=first[2].shape[:2]
            reference_focal,source=resolve_focal(reference_shape,a.focal,getattr(a,'focal_unit','px'),getattr(a,'sensor_width_mm',None),first[3])
            first_original,first_rgb,temporal_focal,_=prepare_camera_frame(first[2],first[3],a)
            temporal_shape=first_rgb.shape[:2]; admit_shape(*temporal_shape); del first_rgb,first_original,first
            def stream():
                for i,t,rgb,meta in frames(p,ignore_focal_metadata=getattr(a,'ignore_focal_metadata',False)):
                    if a.end is not None and i>a.end: break
                    f,_=resolve_focal(rgb.shape[:2],a.focal,getattr(a,'focal_unit','px'),getattr(a,'sensor_width_mm',None),meta)
                    require_temporal_camera(rgb.shape[:2],f,reference_shape,reference_focal)
                    original=rectify(rgb,reference_focal,a.lens_mode,a.distortion)
                    rgb,_=resize_source(original,reference_focal,a.max_mp)
                    if rgb.shape[:2]!=temporal_shape: raise ValueError('Temporal mode requires identical frame dimensions')
                    pending.append((i,t,rgb,original)); yield transform(rgb)
            returned_focal=temporal_focal
            for pred in model.infer_video(stream(),window=a.window,overlap=a.overlap,f_px=temporal_focal,mode=a.temporal):
                actual=float(pred.get('focallength_px',pred.get('focal_length_px',0)))
                if not math.isfinite(actual) or actual<=0: raise ValueError('Invalid temporal focal')
                if returned_focal is None: returned_focal=actual
                if not math.isclose(actual,returned_focal,rel_tol=1e-6,abs_tol=1e-3): raise ValueError('DP2 temporal focal changed within sequence')
                i,t,rgb,original=pending.popleft(); store(i,t,rgb,pred,original,temporal_focal,source)
            if pending: raise RuntimeError('Temporal engine returned fewer predictions than input frames')
        else:
            for i,t,rgb,f in frames(p,ignore_focal_metadata=getattr(a,'ignore_focal_metadata',False)):
                if selected(i):
                    original,rgb,f,source=prepare_camera_frame(rgb,f,a)
                    log.info('DP2 input %d x %d (%.2f MP), source %d x %d, model %s',rgb.shape[1],rgb.shape[0],rgb.shape[0]*rgb.shape[1]/1e6,original.shape[1],original.shape[0],a.model)
                    admit_shape(*rgb.shape[:2]); store(i,t,rgb,model.infer(transform(rgb),f_px=f),original,f,source)
        if not metadata: raise ValueError('No selected frames')
        atomic_json(cache/"depth_manifest.json", {"signature": depth_signature(a), "frames":metadata})
        log.info('Sealing depth cache'); seal_depth(out)
        report_memory(torch, "depth"); progress('depth',len(metadata),len(metadata),True)
        return
    verify_depth(out, a)
    manifest=json.loads((cache/"depth_manifest.json").read_text())
    if manifest["signature"]!=depth_signature(a): raise ValueError("Depth cache parameters changed")
    metadata=manifest["frames"]; progress('sharp',total=len(metadata))
    semantic=getattr(a,'semantic','off')
    if semantic!='off':
        from geometry_cache import refine_frame
        for m in metadata:
            m['semantic_geometry']=refine_frame(out,m,semantic,getattr(a,'runtime_cache',None))
    def effective_depth(m):
        path=out/'semantic'/(m['name']+'.refined.npz')
        return read_depth(path if semantic!='off' and path.exists() else cache/(m['name']+'.npz'))
    human_path=getattr(a,'human_guidance',None)
    raw_human=getattr(a,'human_pointmap',None)
    if raw_human:
        from sapiens_guidance import prepare
        if len(metadata)!=1: raise ValueError('Human pointmap requires one processed image')
        folder=out/'human'; folder.mkdir(exist_ok=True)
        human_path=folder/'guidance.npz'
        from camera_contract import intrinsics
        m=metadata[0]
        prepare(raw_human,cache/(m['name']+'.png'),human_path,reference_K=intrinsics(m['focal_px'],(m['height'],m['width'])),device='cuda')
    human_applied=False
    transactional=getattr(a,'human_method','grade') in ('ray-transaction','ray-hybrid-transaction','ray-hybrid-torch-transaction')
    if human_path:
        from human_depth import load_guidance
        if len(metadata)!=1: raise ValueError('Human guidance requires one processed image')
        m=metadata[0]; n=m['name']; human_dir=out/'human'; human_dir.mkdir(exist_ok=True)
        human_reference=effective_depth(m)
        hybrid,report=load_guidance(human_path,cache/(n+'.png'),human_reference,m['focal_px'],fusion=getattr(a,'human_fusion','legacy'),device='cuda',local_diagnostics_path=human_dir/(n+'.admission.npz'),fusion_preset=getattr(a,'fusion_preset','balanced'))
        human_applied=report.get('guidance_applied',True)
        if not human_applied: log.warning('Human guidance skipped: %s',report.get('reason'))
        report['method']=getattr(a,'human_method','grade')
        report['effective_method']=report['method'] if human_applied else 'reference_only'
        np.savez_compressed(human_dir/(n+'.npz'),depth=hybrid)
        atomic_json(human_dir/'report.json',report)
        m['human_guidance']=report
        # Transaction exports the unchanged reference depth as a prior, not rendered depth.
        # The hybrid hypothesis remains independently available under human/.
        if not transactional:
            def effective_depth(m): return read_depth(human_dir/(m['name']+'.npz'))
        else:
            m['depth_role']='reference_prior_not_rendered_depth'
    calibration_record=None
    if a.calibration:
        from calibration import evaluate_reference
        if len(metadata)!=1: raise ValueError('Calibration requires exactly one reference image')
        m=metadata[0]
        calibration_record=evaluate_reference(effective_depth(m),m['focal_px'],json.loads(a.calibration))
        a.metric_scale=calibration_record['metric_scale']
        log.info('Final DP2 calibration: distance %.4f m, scale %.6f',calibration_record['estimated_m'],a.metric_scale)
    grade=grade_options(a.grade_profile,k) if a.quality=='enhanced' else None
    injection_reports={}
    if grade: log.info('Depth grade profile: %s (%s, min slope %.2f)',grade['profile'],grade['grade_curve'],grade['grade_min_slope'])
    predictor=None
    checkpoint=getattr(a,'sharp_checkpoint',None)
    sharp_version=None
    if 'PLY' in formats and a.quality=='enhanced' and checkpoint and a.runtime_cache and not transactional and not getattr(a,'save_native_reference',False):
        from pipeline import file_digest
        import sharp, sharp_ext, PIL
        def package_hash(module):
            root=Path(module.__file__).parent
            return [(str(p.relative_to(root)),file_digest(p)) for p in sorted(root.rglob('*.py'))]
        sharp_version=[file_digest(checkpoint),package_hash(sharp),package_hash(sharp_ext),file_digest(__file__),*[file_digest(Path(__file__).with_name(name)) for name in ("guarded_ray.py","guarded_transport.py","human_refinement.py","human_depth.py","multiband_fusion.py","robust_fusion.py","graph_multigrid.py","fusion_presets.py","geometry_sampler.py","deformation_field.py","local_admission.py","cross_source.py","pointmap_validation.py","camera_contract.py","metric_contract.py","sharp_metric_grade.py","refinement.py","sharp_ply_encoding.py")],torch.__version__,torch.version.cuda,torch.cuda.get_device_name(),np.__version__,PIL.__version__]
    def get_predictor():
        nonlocal predictor
        if predictor is None:
            log.info('Loading SHARP')
            predictor=create_predictor(PredictorParams())
            state=torch.load(checkpoint,map_location='cpu',weights_only=True) if checkpoint else torch.hub.load_state_dict_from_url(DEFAULT_MODEL_URL,map_location='cpu')
            predictor.load_state_dict(state); predictor.eval().to('cuda')
        return predictor
    def release_predictor():
        nonlocal predictor
        predictor=None
        torch.cuda.empty_cache()
    scale=max((float(np.max(np.divide(1,d,out=np.zeros_like(d),where=np.isfinite(d)&(d>0)))) for d in (effective_depth(m)*a.metric_scale for m in metadata)),default=1.) or 1.
    metric_rows=[]
    metric_manifest=out/"metric_local.json"
    metric_manifest.unlink(missing_ok=True)
    for frame_count,m in enumerate(metadata,1):
        n=m['name']; rgb=np.array(Image.open(cache/(n+'.png')).convert('RGB'),copy=True); d=effective_depth(m)*a.metric_scale; f=m['focal_px']; valid=np.isfinite(d)&(d>0)
        background=~valid if a.background=='invalid' else None
        if a.near>0: valid &= d>=a.near
        if a.far>0: valid &= d<=a.far
        if 'MAPS' in formats:
            from scene_maps import export as export_maps
            from shared_geometry import get_maps
            export_maps(out/'MAPS',n,d,f,a.near,a.far,maps=get_maps(d,f,a.near,a.far,a.runtime_cache))
        if 'NPZ' in formats: np.savez_compressed(out/'NPZ'/(n+'.npz'),depth=np.where(valid,d,np.nan),focallength_px=f,valid=valid)
        if 'RGB' in formats: Image.fromarray(np.where(valid[...,None],rgb,0) if (a.near or a.far or background is not None) else rgb).save(out/'RGB'/(n+'.png'))
        if 'PNG16' in formats:
            inv=np.divide(1,d,out=np.zeros_like(d),where=valid); Image.fromarray(np.round(inv/scale*65535).astype(np.uint16)).save(out/'PNG16'/(n+'.png')); m['inverse_depth_scale']=scale
        if 'EXR' in formats:
            import OpenEXR
            with OpenEXR.File({}, {'Z':np.where(valid,d,np.nan).astype(np.float32)}) as exr: exr.write(str(out/'EXR'/(n+'.exr')))
        if a.quality == "direct" and "PLY" in formats:
            log.info('Writing frame %s',n)
            from direct_gs import initialize, save
            from direct_cache import build
            native=cache/(n+'.native.png')
            native=native if a.sampling=='surface-native' and native.is_file() else None
            depth_path=out/'semantic'/(n+'.refined.npz')
            if semantic=='off' or not depth_path.exists(): depth_path=cache/(n+'.npz')
            def generate():
                if a.sampling=='surface-native':
                    from native_detail import upsample,native_camera
                    native=cache/(n+'.native.png')
                    high_rgb=np.array(Image.open(native).convert('RGB'),copy=True) if native.is_file() else rgb
                    high_f=native_camera(f,d.shape,high_rgb.shape[:2])
                    high_d=upsample(d,rgb,high_rgb)
                    log.info('Native detail grid %d x %d from DP2 %d x %d; interpolated depth, original RGB',high_rgb.shape[1],high_rgb.shape[0],rgb.shape[1],rgb.shape[0])
                    save(out/"PLY"/(n+".ply"),*initialize(high_d,high_rgb,high_f,a.point_budget,a.near,a.far,'surface',getattr(a,'max_stretch',4.)))
                    del high_d,high_rgb
                else:
                    save(out/"PLY"/(n+".ply"),*initialize(d,rgb,f,a.point_budget,a.near,a.far,a.sampling,getattr(a,'max_stretch',4.)))
            config=dict(frame=n,focal=f,metric_scale=a.metric_scale,budget=a.point_budget,near=a.near,far=a.far,sampling=a.sampling,max_stretch=getattr(a,'max_stretch',4.))
            build(out/'PLY'/(n+'.ply'),depth_path,cache/(n+'.png'),native,config,getattr(a,'runtime_cache',None),generate)
            if a.sampling=='surface-native':
                from native_detail import native_camera
                shape=rgb.shape[:2]
                if native is not None:
                    with Image.open(native) as im: shape=(im.height,im.width)
                m['splat_grid']={'width':shape[1],'height':shape[0],'focal_px':native_camera(f,d.shape,shape),'depth':'RGB-guided interpolation, not native DP2 inference'}
        if a.quality=='enhanced' and 'PLY' in formats:
            def generate_sharp():
                with torch.inference_mode():
                    if a.quality=='original': g=predict_image(get_predictor(),rgb,f,torch.device('cuda'))
                    else:
                        from sharp_metric_grade import predict_metric_grade
                        raw_depth=human_reference if human_applied and getattr(a,"human_method","grade") in ("ray","ray-covariance","ray-transaction","ray-hybrid-transaction","ray-hybrid-torch-transaction") else d/a.metric_scale
                        injection_report={}
                        geometry_dir=out/'geometry_checks'; geometry_dir.mkdir(exist_ok=True)
                        native_callback=None
                        if getattr(a,'save_native_reference',False):
                            from native_reference import publish
                            native_callback=lambda native,report: publish(out,n,native,f,rgb.shape[:2],report,upstream_save_ply)
                        try:
                            g=predict_metric_grade(get_predictor(),rgb,f,raw_depth,torch.device('cuda'),grade['grade_curve'],grade['grade_min_slope'],injection_report,native_callback=native_callback)
                        except Exception as exc:
                            injection_report.update(status='failed',error=str(exc))
                            atomic_json(geometry_dir/(n+'.json'),dict(status='failed',depth_grade=grade,sharp_injection_scale=injection_report))
                            raise
                        injection_reports[n]=dict(injection_report)
                        log.info('SHARP native normalization %.6fx; focal/width %.6f; target Z relative error %.3g; no downstream correction',injection_report['native_global_scale'],injection_report['focal_over_width'],injection_report['target_z_max_relative_error'])
                        log.info('SHARP native forward calls %d; composer replay calls %d; retained tensor storage %.1f MiB (not peak VRAM)',injection_report['neural_forward_calls'],injection_report['composer_replay_calls'],injection_report['retained_composer_tensor_storage_bytes']/2**20)
                        spatial=injection_report['paired_prior_audit']
                        log.info('SHARP grade spatial proxy: %s (%d unique pixels, %.1f%% prior coverage); reconstruction quality unqualified',spatial['shape_comparison'],spatial['matched_unique_pixels'],100*spatial['prior_pixel_coverage'])
                        if injection_report['geometry_risk_flags']:
                            log.warning('SHARP grade geometry risk flags: %s',', '.join(injection_report['geometry_risk_flags']))
                        # Persist before any subsequent human/refinement transaction can fail.
                        atomic_json(geometry_dir/(n+'.json'),dict(status='pending',depth_grade=grade,sharp_injection_scale=injection_report))
                        if human_applied and getattr(a,"human_method","grade") in ("ray","ray-covariance"):
                            if a.human_method=="ray-covariance":
                                from guarded_transport import apply
                            else:
                                from guarded_ray import apply
                            g,ray_report=apply(g,human_reference,hybrid,f)
                            injection_report["ray_guard"]=ray_report
                            injection_reports[n]=dict(injection_report)
                            log.info("Guarded ray correction: %s",ray_report)
                        if transactional:
                            from transaction_runner import atomic_report
                            # Preserve the unmodified DP2+SHARP baseline as a separate PLY.
                            baseline_path=human_dir/(n+'.baseline.ply')
                            baseline_check=collapse_check(d,g.mean_vectors[...,2].detach().float().cpu().numpy()*a.metric_scale)
                            if baseline_check['status']!='passed': raise RuntimeError('Transactional baseline failed geometry check')
                            save_ply(scale_gaussians(g,a.metric_scale),f,rgb.shape[:2],baseline_path)
                            decision=dict(status='rollback',reason='guidance_not_applied',strength=0.)
                            if human_applied:
                                try:
                                    from enhanced_transaction import apply as apply_transaction
                                    # Release the predictor before the independent raster evaluation.
                                    release_predictor()
                                    with np.load(human_dir/(n+'.admission.npz'),allow_pickle=False) as admission_file:
                                        admission=admission_file['depth_weight']
                                    candidate,decision=apply_transaction(g,human_reference,hybrid,admission,rgb,f,transport_mode={"ray-hybrid-torch-transaction":"hybrid-torch","ray-hybrid-transaction":"hybrid"}.get(a.human_method,"similarity"))
                                    candidate_check=collapse_check(d,candidate.mean_vectors[...,2].detach().float().cpu().numpy()*a.metric_scale)
                                    if candidate_check['status']!='passed':
                                        decision.update(status='rollback',reason='candidate_geometry_check_failed',strength=0.,changed=0)
                                    elif decision['status']=='accepted':
                                        g=candidate
                                except Exception as exc:
                                    # No proposal is published on a missing rasterizer or failed evaluation.
                                    log.warning('Enhanced transaction rejected: %s',exc)
                                    decision=dict(status='rollback',reason='transaction_failed',error=str(exc),strength=0.)
                            from metric_integrity import digest
                            decision.update(baseline_path=baseline_path.name,baseline_sha256=digest(baseline_path),depth_export='reference_prior_not_rendered_depth')
                            m['human_guidance']['transaction']=decision
                            m['human_guidance']['effective_method']=a.human_method if decision['status']=='accepted' else 'reference_only'
                            injection_report['human_transaction']=decision
                            injection_reports[n]=dict(injection_report)
                    native=cache/(n+'.native.png'); original=np.array(Image.open(native).convert("RGB"),copy=True) if a.refine and native.exists() else rgb
                    g=apply_refinement(g,original,f*original.shape[1]/rgb.shape[1],a,d/a.metric_scale)
                    # User/calibration scene scale is independent of native SHARP normalization.
                    g=scale_gaussians(g,a.metric_scale)
                    # Reject pathological injection before clipping can hide it.
                    if grade is not None:
                        check=collapse_check(d,g.mean_vectors[...,2].detach().float().cpu().numpy())
                        check['depth_grade']=grade
                        check['sharp_injection_scale']=injection_report
                        check['scene_metric_scale']=float(a.metric_scale)
                        check['effective_gaussian_scale']=float(injection_report['applied_correction']*a.metric_scale)
                        (out/'geometry_checks').mkdir(exist_ok=True)
                        atomic_json(out/'geometry_checks'/(n+'.json'),check)
                        log.info('Geometry check %s: %.2f%% of positive centers below %.6f m',check['status'],100*check['fraction_below_threshold'],check['threshold_m'])
                        if check['status']!='passed':
                            raise RuntimeError('Depth injection geometry rejected: gross near-field collapse or invalid camera Z. Depth cache retained. Compare Direct GS and Bounded; see geometry_checks/'+n+'.json')
                    g=clip_gaussians(g,a.near,a.far,background,f)
                    log.info('Writing frame %s',n)
                    destination=out/'PLY'/(n+'.ply')
                    if transactional:
                        from shutil import copyfile
                        tmp=destination.with_suffix('.partial.ply')
                        try:
                            if decision['status']=='accepted': save_ply(g,f,rgb.shape[:2],tmp)
                            else: copyfile(baseline_path,tmp)
                            tmp.replace(destination)
                        finally: tmp.unlink(missing_ok=True)
                        decision['output_sha256']=digest(destination)
                        atomic_report(human_dir/'transaction.json',decision)
                        atomic_json(human_dir/'report.json',m['human_guidance'])
                        # Rewrite the geometry report with the actual published PLY digest.
                        atomic_json(out/'geometry_checks'/(n+'.json'),check)
                    else: save_ply(g,f,rgb.shape[:2],destination)
            # Cache entries only contain the Enhanced PLY/report, never the
            # immutable native reference. A/B publication must execute inference.
            if sharp_version is not None and not transactional and not getattr(a,'save_native_reference',False):
                from sharp_cache import build as build_sharp
                report=out/'geometry_checks'/(n+'.json'); report.parent.mkdir(exist_ok=True)
                depth_path=out/'semantic'/(n+'.refined.npz')
                if semantic=='off' or not depth_path.exists(): depth_path=cache/(n+'.npz')
                if human_path: depth_path=human_dir/(n+'.npz')
                build_sharp(out/'PLY'/(n+'.ply'),report,a.runtime_cache,dict(frame=n,focal=f,metric_scale=a.metric_scale,near=a.near,far=a.far,background=a.background,grade=grade,human_method=getattr(a,'human_method','grade'),human_applied=human_applied,human_reference_digest=__import__('hashlib').sha256(human_reference.tobytes()).hexdigest() if human_path else None),[depth_path,cache/(n+'.png')],sharp_version,generate_sharp)
            else: generate_sharp()
        if a.quality in ('direct','enhanced') and 'PLY' in formats:
            from metric_artifacts import record
            metric_rows.append(record(out,frame_count-1,n,np.where(valid,d,np.nan),f,m))
        log.info('Frame %s complete',n); progress('sharp',frame_count,len(metadata))
    if metric_rows:
        from metric_artifacts import atomic_manifest
        atomic_manifest(metric_manifest,dict(frame='metric_camera_z_m',views=metric_rows,metric_scale=float(a.metric_scale),scale_status='reference_distance_calibrated' if calibration_record else 'estimated_or_user_scaled',source=str(p),requires_independent_validation=True))
    if gpu_required: report_memory(torch, 'sharp')
    atomic_json(out/'animation.json', {'source':str(p),'kind':k,'frames':metadata,'formats':sorted(formats),'metric_scale':a.metric_scale,'calibration':calibration_record,'quality':a.quality,'background':a.background,'sampling':a.sampling if a.quality=='direct' else None,**({'max_stretch':a.max_stretch} if getattr(a,'max_stretch',4.)!=4 else {}),'depth_grade':grade,'near':a.near,'far':a.far,'scale_contract':{'scene_metric_scale':a.metric_scale,'sharp_injection_expected_ndc_scale':None,'sharp_injection_method':'native_composer_metric_grade' if a.quality=='enhanced' else None,'sharp_injection_per_frame':injection_reports if a.quality=='enhanced' else None,'focal_scaled_with_scene':False}}); progress('sharp',len(metadata),len(metadata),True); print("SHARP2_RESULT="+str(out),flush=True)

def atomic_json(path, value):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(value,indent=2),encoding='utf-8'); tmp.replace(path)
def read_depth(path):
    import numpy as np
    with np.load(path) as data: return data['depth']
def new_job(a):
    p=Path(a.input).resolve(); out=Path(a.output or p.parent/(p.stem+'_Sharp2'))/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]); out.mkdir(parents=True,exist_ok=False); return out.resolve()
def depth_signature(a):
    p=Path(a.input).resolve(); paths=sorted(x for x in p.iterdir() if x.suffix.lower() in IMAGES) if p.is_dir() else [p]
    return dict(camera_contract_version=1,ignore_focal_metadata=bool(getattr(a,"ignore_focal_metadata",False)),focal_unit=getattr(a,"focal_unit","px"),sensor_width_mm=getattr(a,"sensor_width_mm",None),source=[[str(x),x.stat().st_size,x.stat().st_mtime_ns] for x in paths], **{k:getattr(a,k) for k in ('start','end','step','focal','model','precision','temporal','window','overlap','max_mp','lens_mode','distortion')})
def report_memory(torch, phase):
    log.info('Phase %s peak allocated %.2f GiB; reserved %.2f GiB',phase,torch.cuda.max_memory_allocated()/2**30,torch.cuda.max_memory_reserved()/2**30)
def seal_depth(out):
    cache=Path(out)/'cache'
    Cache(out).commit('cache', [p.name for p in cache.iterdir() if p.is_file() and p.name!='complete.json'])

def verify_depth(out, a):
    cache=Path(out)/'cache'
    if not Cache(out).valid('cache'): raise ValueError('Depth cache incomplete or corrupted; regenerate depth')
    manifest=json.loads((cache/'depth_manifest.json').read_text())
    if manifest['signature']!=depth_signature(a): raise ValueError('Depth cache parameters changed')
    for m in manifest['frames']:
        for ext in ('.npz','.png'):
            if not (cache/(m['name']+ext)).is_file(): raise ValueError('Missing depth artifact')

def validate_hd(a):
    if getattr(a,'hd_normal_map',None) and not getattr(a,'hd_visibility',False): raise ValueError('HD normal map requires --hd-visibility')
    if a.hd_mode=='off':
        if getattr(a,'hd_visibility',False): raise ValueError('HD visibility requires HD refinement')
        return
    if a.quality!='direct' or kind(a.input)!='image' or 'PLY' not in a.formats.split(','):
        raise ValueError('HD refinement requires a single Direct GS image with PLY export')
    if not 1<=a.hd_steps<=100 or not math.isfinite(a.hd_max_mp) or a.hd_max_mp<0:
        raise ValueError('Invalid HD refinement steps / resolution')


def run_hd_stage(a,out):
    if a.hd_mode=='off':return
    cmd=[sys.executable,'-X','faulthandler','-u',str(Path(__file__).with_name('refine_surface.py')),str(out),'--mode',a.hd_mode,'--steps',str(a.hd_steps),'--max-mp',str(a.hd_max_mp)]
    if getattr(a,'hd_visibility',False): cmd.append('--visibility')
    if getattr(a,'hd_normal_map',None): cmd.extend(['--normal-map',str(Path(a.hd_normal_map).resolve())])
    log.info('Starting isolated HD refinement worker')
    try:code=subprocess.run(cmd).returncode
    except OSError as e:
        log.warning('Could not launch HD worker: %s',e);code=-1
    if code or not (out/'hd_refinement.json').is_file():
        # Base reconstruction is valid even if the optional GPU stage fails.
        atomic_json(out/'hd_refinement.json',{'status':'failed','exit_code':code,'output':None})
        log.warning('HD refinement failed or produced no status (%s); original PLY retained',code)
    else:log.info('HD refinement worker exited')


def validate_enhanced_topology(a):
    solver=getattr(a,'topology_geometry_solver','gradient')
    if solver not in ('gradient','lm') or (solver!='gradient' and not getattr(a,'enhanced_topology',False)):raise ValueError('Topology geometry solver requires Enhanced topology')
    if not getattr(a,'enhanced_topology',False):return
    if (a.quality!='enhanced' or kind(a.input)!='image' or 'PLY' not in a.formats.split(',') or a.near or a.far or a.background!='off' or a.refine or a.semantic!='off' or getattr(a,'human_guidance',None) or getattr(a,'human_pointmap',None)):
        raise ValueError('Enhanced topology requires an unclipped Enhanced still with unmodified depth prior and no legacy refinement')
    if not 0<=a.topology_max_new<=4096 or not 1<=a.topology_groups<=32 or not math.isfinite(a.topology_max_mp) or a.topology_max_mp<=0:raise ValueError('Invalid Enhanced topology budget')


def run_enhanced_topology_stage(a,out):
    if not getattr(a,'enhanced_topology',False):return
    report=out/'topology_refinement.json'
    cmd=[sys.executable,'-X','faulthandler','-u',str(Path(__file__).with_name('refine_topology.py')),str(out),'--enhanced','--contextual','--loss-aware','--geometry-refine','--geometry-solver',getattr(a,'topology_geometry_solver','gradient'),'--color-solver','cached','--fit-steps','32','--split-placement','multisource','--max-new',str(a.topology_max_new),'--local-groups',str(a.topology_groups),'--max-mp',str(a.topology_max_mp),'--summary-output',str(report)]
    try:code=subprocess.run(cmd).returncode
    except OSError:code=-1
    if code or not report.is_file():
        atomic_json(report,dict(status='failed',exit_code=code,output=None,base_retained=True))
        log.warning('Enhanced topology failed; original PLY and metric manifest retained')


def orchestrate(a):
    validate_hd(a)
    validate_enhanced_topology(a)
    progress('prepare')
    if getattr(a,"auto_resume",False) and not a.resume_depth and not a.output:
        from resume_index import find
        candidate=find(a.input,depth_signature(a))
        if candidate:
            try: verify_depth(candidate,a); a.resume_depth=str(candidate)
            except (OSError,ValueError,KeyError): log.warning('Invalid prior depth cache; recomputing')
    if a.resume_depth:
        previous=Path(a.resume_depth).resolve()
        verify_depth(previous,a)
        out=new_job(a)
        shutil.copytree(previous/'cache',out/'cache')
    else: out=new_job(a)
    if getattr(a,'human_fusion','legacy')=='screened-guarded':
        from fusion_presets import resolve
        preset=resolve(getattr(a,'fusion_preset','balanced'))
        snapshot=out/'fusion_preset.json'
        atomic_json(snapshot,dict(schema_version=1,base=preset['base'],overrides=preset['settings']))
        a.fusion_preset=str(snapshot.resolve())
    log.info('Job directory: %s',out)
    print('SHARP2_JOB='+str(out),flush=True)
    args=[sys.executable,'-X','faulthandler','-u',str(Path(__file__).resolve()),a.input]
    for k in ('start','end','step','focal','focal_unit','sensor_width_mm','near','far','background','model','quality','precision','temporal','window','overlap','formats','max_mp','metric_scale','refine','point_budget','max_stretch','lens_mode','distortion','calibration','sampling','grade_profile','semantic','runtime_cache','sharp_checkpoint','human_guidance','human_pointmap','human_method','human_fusion','fusion_preset'):
        v=getattr(a,k,None)
        if v is not None: args += ['--'+k.replace('_','-')+'='+str(v)]
    if getattr(a,'ignore_focal_metadata',False): args += ['--ignore-focal-metadata']
    if getattr(a,'save_native_reference',False): args += ['--save-native-reference']
    phases=['sharp'] if a.resume_depth else ['depth','sharp']
    for phase in phases:
        if phase=='sharp' and a.semantic!='off':
            folder=out/'semantic'; folder.mkdir(exist_ok=True)
            for mode,model in [('normals',a.normal_model),('sam',a.sam_model)]:
                if a.semantic not in (mode,'both'): continue
                cmd=[sys.executable,'-u',str(Path(__file__).with_name('semantic_worker.py')),str(out),mode,'--model',model,'--resolution',str(a.semantic_resolution)]
                revision=a.normal_revision if mode=="normals" else a.sam_revision
                if revision: cmd += ['--revision',revision]
                from runtime_cache import semantic_key,restore,publish,immutable_revision
                cache=None; key=None; hit=False; started=time.perf_counter()
                try:
                    if a.runtime_cache and immutable_revision(revision):
                        cache=Cache(a.runtime_cache)
                        key=semantic_key(cache,out,mode,model,a.semantic_resolution,revision)
                        hit=restore(cache,key,folder)
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    log.warning('Optional semantic cache read failed: %s',exc)
                    cache=None
                if hit: code=0
                else:
                    for path in folder.glob('*.'+mode+'.npz'): path.unlink()
                    try: code=subprocess.run(cmd).returncode
                    except OSError: code=-1
                    if not code and cache:
                        try: publish(cache,key,list(folder.glob('*.'+mode+'.npz')))
                        except (OSError,ValueError,TypeError) as exc:
                            log.warning('Optional semantic cache publication failed: %s',exc)
                log.info('Semantic %s cache_hit=%s elapsed=%.2fs',mode,hit,time.perf_counter()-started)
                atomic_json(folder/(mode+'.json'),{'exit_code':code,'model':model})
                if code:
                    for path in folder.glob('*.'+mode+'.npz'): path.unlink()
                    log.warning('Optional %s failed; continuing without it',mode)
        log.info('Starting isolated %s worker',phase)
        started=time.perf_counter()
        subprocess.run(args+['--phase',phase,'--job-dir',str(out)],check=True)
        log.info('Phase %s elapsed=%.2fs',phase,time.perf_counter()-started)
        log.info('Worker %s exited',phase)
    run_hd_stage(a,out)
    run_enhanced_topology_stage(a,out)
    if a.advanced:
        cmd=[sys.executable,str(Path(__file__).with_name("advanced_worker.py")),str(out),"--budget",str(a.advanced_budget)]
        if a.subject_mask: cmd += ["--subject-mask",a.subject_mask]
        if a.runtime_cache: cmd += ["--runtime-cache",a.runtime_cache]
        try: code=subprocess.run(cmd).returncode
        except OSError: code=-1
        if code: log.warning("Advanced candidate failed; original retained")

def main():
    logging.basicConfig(level=logging.INFO,format='%(asctime)s [%(levelname)s] %(message)s'); p=argparse.ArgumentParser(); p.add_argument('input'); p.add_argument('--output'); p.add_argument('--lens-mode',choices=['corrected','brown'],default='corrected'); p.add_argument('--distortion',default='0,0,0,0,0'); p.add_argument('--hd-mode',choices=['off','color','coverage'],default='off'); p.add_argument('--hd-steps',type=int,default=12); p.add_argument('--hd-max-mp',type=float,default=1.); p.add_argument('--hd-visibility',action='store_true'); p.add_argument('--hd-normal-map'); p.add_argument('--refine',type=int,choices=[0,1],default=0); p.add_argument('--point-budget',type=int,default=2500000); p.add_argument('--sampling',choices=['adaptive','uniform','surface','surface-native'],default='adaptive'); p.add_argument('--max-stretch',type=float,default=4.,help='Surface footprint stretch cap (surface samplings only); higher closes grazing-angle cracks but may smear unseen areas'); p.add_argument('--save-native-reference',action='store_true',help='Save separately audited uncalibrated native SHARP PLY for still comparison'); p.add_argument('--grade-profile',choices=['auto','bounded','legacy'],default='auto'); p.add_argument('--calibration',help='JSON normalized a,b and distance_m; single image DP2 methods only'); p.add_argument('--max-mp',type=float,default=0); p.add_argument('--metric-scale',type=float,default=1); p.add_argument('--start',type=int,default=0); p.add_argument('--end',type=int); p.add_argument('--step',type=int,default=1); p.add_argument('--focal',type=float,default=0); p.add_argument('--focal-unit',choices=['px','mm35','mm','hfov','vfov','dfov'],default='px'); p.add_argument('--sensor-width-mm',type=float,help='Active sensor width in upright image direction for physical mm'); p.add_argument('--ignore-focal-metadata',action='store_true',help='Ignore focal EXIF only; preserve upright image orientation'); p.add_argument('--near',type=float,default=0); p.add_argument('--far',type=float,default=0); p.add_argument('--model',choices=['s','b','l','h'],default='l'); p.add_argument('--quality',choices=['original','enhanced','direct'],default='enhanced'); p.add_argument('--precision',choices=['auto','bf16','fp16','fp32'],default='auto'); p.add_argument('--temporal',choices=['independent','buffered','unbuffered'],default=None); p.add_argument('--window',type=int,default=16); p.add_argument('--overlap',type=int,default=4); p.add_argument("--background",choices=["off","invalid"],default="off"); p.add_argument('--formats',default='PLY,NPZ,PNG16'); p.add_argument("--phase",choices=["controller","depth","sharp"],default="controller",help=argparse.SUPPRESS); p.add_argument("--job-dir",help=argparse.SUPPRESS); p.add_argument("--resume-depth"); p.add_argument('--semantic',choices=['off','normals','sam','both'],default='off'); p.add_argument('--normal-model',default='prs-eth/marigold-normals-v1-1'); p.add_argument('--sam-model',default='facebook/sam-vit-base'); p.add_argument('--semantic-resolution',type=int,default=768); p.add_argument("--advanced",action="store_true"); p.add_argument("--advanced-budget",type=int,default=2500000); p.add_argument("--subject-mask"); p.add_argument("--auto-resume",action="store_true"); p.add_argument("--runtime-cache"); p.add_argument("--normal-revision"); p.add_argument("--sam-revision"); p.add_argument("--sharp-checkpoint"); p.add_argument("--human-guidance",type=lambda x:str(Path(x).resolve())); p.add_argument("--human-pointmap",type=lambda x:str(Path(x).resolve())); p.add_argument("--human-fusion",choices=["legacy","multiband","multiband-guarded","screened-guarded"],default="legacy"); p.add_argument("--fusion-preset",default="balanced",help="Built-in profile or JSON file for screened-guarded fusion"); p.add_argument("--human-method",choices=["grade","ray","ray-covariance","ray-transaction","ray-hybrid-transaction","ray-hybrid-torch-transaction"],default="grade"); p.add_argument('--enhanced-topology',action='store_true'); p.add_argument('--topology-max-new',type=int,default=12); p.add_argument('--topology-groups',type=int,default=8); p.add_argument('--topology-max-mp',type=float,default=1.);p.add_argument('--topology-geometry-solver',choices=['gradient','lm'],default='gradient'); a=p.parse_args(); validate_hd(a); validate_enhanced_topology(a);
    if a.human_method in ('ray-transaction','ray-hybrid-transaction','ray-hybrid-torch-transaction') and (a.human_fusion!='screened-guarded' or a.quality!='enhanced' or 'PLY' not in a.formats.split(',') or a.near or a.far or a.background!='off' or a.refine):
        p.error('Ray transaction pilot requires screened-guarded Enhanced still PLY without clipping or refinement')
    if a.human_fusion=='screened-guarded':
        from fusion_presets import resolve,PROFILES
        if a.fusion_preset not in PROFILES:a.fusion_preset=str(Path(a.fusion_preset).resolve())
        resolve(a.fusion_preset)
    elif a.fusion_preset!='balanced':p.error('Fusion preset requires screened-guarded')
    if a.human_fusion!="legacy" and not (a.human_guidance or a.human_pointmap): p.error("Multiband fusion requires human guidance or pointmap")
    if a.human_guidance and a.human_pointmap: p.error("Choose one human guidance input")
    if (a.human_guidance or a.human_pointmap) and (a.quality!="enhanced" or kind(a.input)!="image"): p.error("Human guidance requires Enhanced still image")
    if a.advanced and (a.quality!="direct" or kind(a.input)!="image" or "PLY" not in a.formats.split(",") or not a.point_budget<=a.advanced_budget<=5000000): p.error("Advanced pilot requires Direct GS still PLY and budget >= initial budget, <= 5M")
    if a.semantic!='off' and (kind(a.input)!='image' or a.quality=='original' or a.semantic_resolution<128 or a.semantic_resolution>2048): p.error('Semantic pilot requires a DP2 still image and resolution 128–2048')
    from direct_gs import check_max_stretch
    try: check_max_stretch(a.max_stretch,a.quality,a.sampling)
    except ValueError as exc: p.error(str(exc))
    a.temporal=a.temporal or ('independent' if kind(a.input)=='sequence' else 'buffered'); orchestrate(a) if a.quality in ("enhanced","direct") and a.phase=="controller" else run(a)
if __name__=='__main__': main()



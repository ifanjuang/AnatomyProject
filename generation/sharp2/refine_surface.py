"""Opt-in single-view Direct GS HD refinement. Geometry is frozen.
Uses the selected gsplat worker for full-frame rasterization.
The original PLY and cache are never rewritten. Only accepted candidates export.
"""
import argparse
import logging
import json
import math
import time
import uuid
from pathlib import Path
import shutil
import numpy as np
from PIL import Image
from refine_direct import load_reference, camera_for_resize, rgb_from_sh, sh_from_rgb, RGB_FIELDS
from ply_audit import audit, columns, read_vertices
from pipeline import Cache


def reference(job, frame, max_mp, *, enhanced=False):
    job=Path(job).resolve()
    if not Cache(job).valid('cache'): raise ValueError('Refinement requires an intact sealed depth cache')
    if enhanced:
        import re
        if not re.fullmatch(r'\d{6,}',frame):raise ValueError('invalid Enhanced frame name')
        from enhanced_ply import inspect
        from metric_integrity import digest
        meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
        if meta.get('quality')!='enhanced' or meta.get('sampling') is not None or meta.get('near') or meta.get('far') or meta.get('background','off')!='off':raise ValueError('Expected unclipped Enhanced still')
        if meta.get('kind')!='image' or len(meta['frames'])!=1:raise ValueError('Enhanced topology requires one still')
        m=meta['frames'][0]
        if m['name']!=frame or m.get('human_guidance') or m.get('semantic_geometry'):raise ValueError('Enhanced topology does not yet support altered depth priors')
        f=float(m['focal_px']); ply=job/'PLY'/(frame+'.ply')
        with Image.open(job/'cache'/(frame+'.png')) as im:rgb=np.asarray(im.convert('RGB'))
        if not math.isfinite(f) or f<=0 or rgb.shape[:2]!=(m['height'],m['width']):raise ValueError('invalid Enhanced camera')
        if audit(ply)['status']!='passed':raise ValueError('invalid Enhanced PLY')
        v,_=inspect(ply,f,m['width'],m['height'])
        # Metric handoff is authoritative for the originally published PLY.
        manifest=json.loads((job/'metric_local.json').read_text(encoding='utf-8'))
        rows=manifest['views']
        if len(rows)!=1 or rows[0]['sha256']['ply']!=digest(ply) or rows[0]['sha256']['image']!=digest(job/'cache'/(frame+'.png')):raise ValueError('Enhanced provenance mismatch')
        metric=job/'metric_artifacts'/(frame+'.npy')
        if rows[0]['depth']!=str(metric.relative_to(job)) or rows[0]['sha256']['depth']!=digest(metric):raise ValueError('Enhanced metric depth provenance mismatch')
        with np.load(job/'cache'/(frame+'.npz'),allow_pickle=False) as data: expected=data['depth'].astype(np.float32)*float(meta.get('metric_scale',1))
        expected=np.where(np.isfinite(expected)&(expected>0),expected,np.nan)
        if not np.array_equal(expected,np.load(metric,allow_pickle=False),equal_nan=True):raise ValueError('Enhanced reference depth differs from sealed cache')
    else:ply,v,rgb,f=load_reference(job,frame)
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta.get('kind')!='image' or len(meta['frames'])!=1: raise ValueError('HD pilot supports single still image jobs only')
    h,w=rgb.shape[:2]
    with np.load(job/'cache'/(frame+'.npz')) as data: d=data['depth'].astype(np.float32)
    if d.shape!=(h,w): raise ValueError('Depth / camera size mismatch')
    scale=float(meta.get('metric_scale',1)); near=float(meta.get('near') or 0); far=float(meta.get('far') or 0)
    if not math.isfinite(scale) or scale<=0: raise ValueError('Invalid metric scale')
    d*=scale; valid=np.isfinite(d)&(d>0); fg=valid&(d>=near)
    if far: fg &= d<=far
    # Invalid depth is unknown, not necessarily background. Explicit clipping is supervised separately.
    bg=valid&~fg
    native=job/'cache'/(frame+'.native.png')
    if native.is_file():
        with Image.open(native) as im: rgb=np.asarray(im.convert('RGB'))
    ih,iw=rgb.shape[:2]; ratio=min(1.,math.sqrt(max_mp*1e6/(ih*iw))) if max_mp else 1.
    nw,nh=max(1,int(iw*ratio)),max(1,int(ih*ratio))
    if (nw,nh)!=(iw,ih): rgb=np.asarray(Image.fromarray(rgb).resize((nw,nh),Image.Resampling.LANCZOS))
    def mask_resize(m):return np.asarray(Image.fromarray(m.astype(np.uint8)*255).resize((nw,nh),Image.Resampling.NEAREST))>0
    fg,bg=mask_resize(fg),mask_resize(bg)
    if not fg.any():raise ValueError('No valid foreground reference pixels')
    return ply,v,rgb,fg,bg,camera_for_resize(f,w,h,nw,nh),[w,h],[iw,ih]


def write_candidate(source,dest,rgb,opacity=None):
    """Change exactly RGB DC and (optionally) opacity logits; retain geometry byte-for-byte."""
    source,dest=Path(source),Path(dest)
    if dest.exists() or source.resolve()==dest.resolve():raise ValueError('Output exists')
    v,h=read_vertices(source)
    if not isinstance(v,np.memmap) or h['format']!='binary_little_endian' or h['elements']!=['vertex'] or any(n.startswith('f_rest_') for n in v.dtype.names):raise ValueError('Unsupported Direct GS PLY')
    n=len(v); offset,dtype=v.offset,v.dtype; del v
    rgb=np.asarray(rgb,np.float32)
    if rgb.shape!=(n,3) or not np.isfinite(rgb).all() or (rgb<0).any() or (rgb>1).any():raise ValueError('Invalid candidate RGB')
    if opacity is not None:
        opacity=np.asarray(opacity,np.float32)
        if opacity.shape!=(n,) or not np.isfinite(opacity).all() or (opacity<=0).any() or (opacity>=1).any():raise ValueError('Invalid candidate opacity')
    tmp=dest.with_suffix('.partial')
    if tmp.exists():raise FileExistsError(tmp)
    try:
        shutil.copyfile(source,tmp); out=np.memmap(tmp,dtype=dtype,mode='r+',offset=offset,shape=(n,))
        sh=sh_from_rgb(rgb)
        for i,k in enumerate(RGB_FIELDS):out[k]=sh[:,i]
        if opacity is not None:out['opacity']=np.log(opacity)-np.log1p(-opacity)
        out.flush(); del out
        if audit(tmp)['status']!='passed':raise ValueError('Candidate failed PLY audit')
        tmp.rename(dest)
    finally:tmp.unlink(missing_ok=True)


def score(render,alpha,target,fg,bg,torch):
    # Fixed mask: holes cannot disappear from the score as alpha changes.
    mse=(render[fg]-target[fg]).square().mean()
    missing=(1-alpha[fg]).square().mean()
    leak=alpha[bg].square().mean() if bool(bg.any()) else alpha.new_zeros(())
    return mse+.2*missing+.2*leak, (mse,missing,leak,alpha[fg].mean(),(alpha[fg]>=.95).float().mean())


def metrics(values):
    names=('foreground_mse','missing_alpha_mse','clipped_alpha_mse','foreground_mean_alpha','opaque_fraction')
    d={k:float(v.detach().item()) for k,v in zip(names,values)}
    if not all(math.isfinite(v) for v in d.values()):raise RuntimeError('Nonfinite render metrics')
    d['objective']=d['foreground_mse']+.2*d['missing_alpha_mse']+.2*d['clipped_alpha_mse']
    d['foreground_psnr']=-10*math.log10(max(d['foreground_mse'],1e-12))
    return d


def improves(candidate,baseline,best):
    return (candidate['objective'] < best['objective']-max(1e-9,baseline['objective']*1e-5)
            and candidate['foreground_mse'] <= baseline['foreground_mse']+1e-7
            and candidate['foreground_mean_alpha'] >= baseline['foreground_mean_alpha']-.005
            and candidate['opaque_fraction'] >= baseline['opaque_fraction']-.005
            and candidate['clipped_alpha_mse'] <= baseline['clipped_alpha_mse']+.005)


def optimize(render,initial,initial_opacity,target,fg,bg,mode,steps,torch,progress=lambda *_:None,*,color_regularization=.02):
    """Shared differentiable loop; tests inject a CPU renderer, production uses gsplat."""
    if not math.isfinite(color_regularization) or color_regularization<0:raise ValueError('invalid color regularization')
    color=initial.clone().detach().requires_grad_(True)
    opacity=initial_opacity.clone().detach().requires_grad_(False)
    with torch.no_grad():
        r,a=render(color,opacity); baseline=metrics(score(r,a,target,fg,bg,torch)[1]); best=baseline.copy()
    if baseline['foreground_mean_alpha']<.01:raise RuntimeError('Insufficient initial foreground coverage; check camera')
    before=r.detach(); before_alpha=a.detach(); best_color=color.detach().clone();best_opacity=opacity.detach().clone();best_step=0; best_stage=None
    stages=['color']+(['coverage'] if mode=='coverage' else [])
    history=[]; total=steps*len(stages); done=0; progress(0,total)
    for stage in stages:
        with torch.no_grad():color.copy_(best_color);opacity.copy_(best_opacity)
        opacity.requires_grad_(stage=='coverage')
        groups=[{'params':[color],'lr':.015}]
        if stage=='coverage':groups.append({'params':[opacity],'lr':.005})
        opt=torch.optim.Adam(groups)
        for i in range(steps):
            opt.zero_grad(set_to_none=True); r,a=render(color,opacity)
            objective,_=score(r,a,target,fg,bg,torch)
            loss=objective+color_regularization*(color-initial).square().mean()
            if stage=='coverage':loss=loss+.1*(opacity-initial_opacity).square().mean()
            if not torch.isfinite(loss):raise RuntimeError('Nonfinite refinement loss')
            loss.backward()
            for group in groups:
                for p in group['params']:
                    if p.grad is None or not torch.isfinite(p.grad).all():raise RuntimeError('Nonfinite/missing gradient')
            opt.step()
            with torch.no_grad():
                color.clamp_(0,1)
                if stage=='coverage':
                    # No aggressive pruning, nor nearly-zero/one logits.
                    opacity.copy_(torch.maximum(torch.minimum(opacity,(initial_opacity+.15).clamp(max=.9999)),(initial_opacity-.15).clamp(min=.0001)))
                r,a=render(color,opacity); candidate=metrics(score(r,a,target,fg,bg,torch)[1])
                done+=1; history.append({'step':done,'stage':stage,**candidate})
                if improves(candidate,baseline,best):
                    best=candidate;best_color.copy_(color);best_opacity.copy_(opacity);best_step=done;best_stage=stage
            progress(done,total)
    with torch.no_grad():after,after_alpha=render(best_color,best_opacity)
    return dict(baseline=baseline,best=best,best_step=best_step,best_stage=best_stage,history=history,color=best_color,opacity=best_opacity,before=before,after=after.detach(),before_alpha=before_alpha,after_alpha=after_alpha.detach())


def run(job,frame='000000',mode='color',steps=12,max_mp=1.,antialias=False,*,backend=None,device='cuda',visibility=False,normal_map=None):
    if mode not in ('color','coverage') or not 1<=steps<=100 or not math.isfinite(max_mp) or max_mp<0:raise ValueError('Invalid HD settings')
    ply,v,rgb,fg,bg,K,depth_size,native_size=reference(job,frame,max_mp)
    from metric_integrity import digest
    source_hash=digest(ply)
    if normal_map is not None and not visibility: raise ValueError('normal map requires visibility diagnostics')
    normal_data=None; normal_uncertainty=None; normal_report=dict(source='depth_only')
    if visibility:
        from normal_input import load_aligned_normals
        automatic=Path(job)/'semantic'/(frame+'.normals.npz')
        candidate=Path(normal_map) if normal_map is not None else automatic
        if normal_map is not None or automatic.is_file():
            try:
                normal_data,normal_uncertainty,normal_report=load_aligned_normals(candidate,Path(job)/'cache'/(frame+'.png'),tuple(reversed(depth_size)))
            except (ValueError,KeyError,OSError) as exc:
                if normal_map is not None: raise
                normal_report=dict(source='depth_only',ignored_automatic_map=str(exc))
                logging.getLogger('sharp2').warning('Ignoring unverified automatic normal map: %s',exc)
    import torch
    from raster_backend import RasterBackend
    if device!='cuda' and (device!='cpu' or backend is None): raise ValueError('CPU mode requires injected test backend')
    rasterization=RasterBackend() if backend is None else backend
    if device=='cuda':
        if not torch.cuda.is_available():raise RuntimeError('CUDA unavailable')
        from gpu_budget import configure
        configure(torch,logging.getLogger("sharp2"));torch.cuda.reset_peak_memory_stats()
    def synchronize():
        if device=='cuda': torch.cuda.synchronize()
    def peak_allocated():return torch.cuda.max_memory_allocated() if device=='cuda' else 0
    def peak_reserved():return torch.cuda.max_memory_reserved() if device=='cuda' else 0
    def tensor(x):return torch.tensor(x,dtype=torch.float32,device=device)
    means=tensor(columns(v,('x','y','z'))); quats=tensor(columns(v,('rot_0','rot_1','rot_2','rot_3')))
    scales=tensor(columns(v,('scale_0','scale_1','scale_2'))).exp(); opacity=tensor(np.asarray(v['opacity'])).sigmoid()
    if not bool((means[:,2]>0).all()):raise ValueError('Nonpositive camera Z in Direct GS')
    if not bool(((opacity>=.0001)&(opacity<=.9999)).all()):raise ValueError('Initial opacity outside safe optimization range')
    initial=tensor(rgb_from_sh(columns(v,RGB_FIELDS))); target=tensor(rgb)/255.; h,w=rgb.shape[:2]
    fg=torch.tensor(fg,device=device);bg=torch.tensor(bg,device=device);view=torch.eye(4,device=device)[None];intr=tensor(K)[None]
    near=max(float(means[:,2].min().item())*.1,1e-8)
    def render(c,o):
        r,a,_=rasterization(means,quats,scales,o,c,view,intr,w,h,near_plane=near,packed=True,rasterize_mode='antialiased' if antialias else 'classic')
        return r[0],a[0,...,0]
    def progress(done,total):print('SHARP2_PROGRESS='+json.dumps(dict(phase='refine',done=done,total=total,complete=done==total)),flush=True)
    result=optimize(render,initial,opacity,target,fg,bg,mode,steps,torch,progress)
    synchronize()
    out=Path(job).resolve()/'refinement'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    def image(name,x):Image.fromarray(np.rint(x.detach().cpu().numpy().clip(0,1)*255).astype(np.uint8)).save(out/name)
    for name in ('before','before_alpha'):image(name+'.png',result[name])
    image('proposal.png',result['after']);image('proposal_alpha.png',result['after_alpha'])
    image('target.png',target);image('foreground.png',fg.float())
    # Final transaction uses the actual gsplat rasterizer, not the optimizer's
    # score alone. Preserve the original PLY; no candidate is published on failure.
    from hd_transaction import validate_candidate
    from transaction_runner import atomic_report
    def cpu(t): return t.detach().cpu().numpy()
    state=dict(ids=np.arange(len(v),dtype=np.int64),means=cpu(means),scales=cpu(scales),
               quats=cpu(quats),opacities=cpu(opacity),colors=cpu(initial))
    proposal_color=cpu(result['color']); proposal_opacity=cpu(result['opacity']) if result['best_stage']=='coverage' else state['opacities']
    # Expected depth is a source-view diagnostic, not front-surface ground truth.
    with np.load(Path(job)/'cache'/(frame+'.npz'),allow_pickle=False) as data:
        d=np.asarray(data['depth'],dtype=np.float32)
    meta=json.loads((Path(job)/'animation.json').read_text(encoding='utf-8'))
    d=d*float(meta.get('metric_scale',1))
    depth=np.asarray(Image.fromarray(d).resize((w,h),Image.Resampling.NEAREST),dtype=np.float32)
    camera=dict(K=K.tolist(),view=np.eye(4).tolist(),width=w,height=h)
    options=dict(backend=rasterization.version,near_plane=near,packed=True,
                 rasterize_mode='antialiased' if antialias else 'classic',render_mode='RGB+ED',
                 source_sha256=source_hash,depth_kind='expected_camera_z')
    # The optimization tensors are no longer used. Release geometry and the
    # optimizer's retained candidates before the independent validation pass.
    del means,quats,scales,opacity,initial,view,intr
    del result['color'],result['opacity']
    for key in ('before','after','before_alpha','after_alpha'): del result[key]
    from resident_raster import ResidentAttributes
    resident=ResidentAttributes(state,torch,device)
    vm=tensor(camera['view'])[None]; km=tensor(camera['K'])[None]
    def paired_render(buffers,camera,options):
        opts={k:options[k] for k in ('near_plane','packed','rasterize_mode','render_mode')}
        with torch.no_grad():
            args=resident.sync(buffers)
            synchronize(); started=time.perf_counter()
            r,a,m=rasterization(*args,vm,km,camera['width'],camera['height'],**opts)
            synchronize(); elapsed=(time.perf_counter()-started)*1000
            if r.shape[-1]!=4: raise RuntimeError('RGB+ED output requires four channels')
            info=dict(render_ms=elapsed,peak_allocated_bytes=peak_allocated())
            # Packed IDs are projection/culling evidence, NOT exact alpha contributions.
            if isinstance(m,dict) and m.get('gaussian_ids') is not None:
                info['projected_gaussians']=int(m['gaussian_ids'].numel())
            if isinstance(m,dict) and m.get('isect_ids') is not None:
                info['tile_intersections']=int(m['isect_ids'].numel())
            return cpu(r[0,...,:3]),cpu(a[0,...,0]),cpu(r[0,...,3]),info
    final,decision=validate_candidate(state,proposal_color,proposal_opacity,paired_render,camera,options,
                                      cpu(target),cpu(fg),cpu(bg),depth,out/'transaction')
    output=None
    if digest(ply)!=options['source_sha256']: raise RuntimeError('original PLY changed during validation')
    if decision['status']=='accepted':
        output=out/(frame+'.ply')
        write_candidate(ply,output,final['colors'],final['opacities'] if result['best_stage']=='coverage' else None)
        if digest(ply)!=source_hash:
            output.unlink(missing_ok=True);raise RuntimeError('source changed during PLY export')
    # The optimizer previews are proposals, not the final committed render.
    accepted_rgb,accepted_alpha,_,_=paired_render(final,camera,options)
    Image.fromarray(np.rint(accepted_rgb.clip(0,1)*255).astype(np.uint8)).save(out/'after.png')
    Image.fromarray(np.rint(accepted_alpha.clip(0,1)*255).astype(np.uint8)).save(out/'after_alpha.png')
    contribution_report=None
    if visibility:
        from contribution_weights import attribute
        gm,gq,gs,go,gc=resident.sync(final)
        def visibility_render(c):
            r,a,_=rasterization(gm,gq,gs,go,c,vm,km,w,h,near_plane=near,packed=True,rasterize_mode=options['rasterize_mode'])
            return r[0],a[0,...,0]
        scores=attribute(visibility_render,gc,target,fg,torch,return_tensors=True)
        # Inspect the original depth grid, not a resampled UHD approximation.
        # gsplat uses half-integer pixel centers; the depth contract uses integers.
        dw,dh=depth_size
        dk=K.copy(); dk[0,:]*=dw/w; dk[1,:]*=dh/h
        dk[:2,2]-=.5
        from adaptive_confidence import footprint_confidence,rank_candidates,STATUS
        valid=np.isfinite(d)&(d>0)&(d>=float(meta.get('near') or 0))
        far=float(meta.get('far') or 0)
        if far: valid &= d<=far
        depth_tensor=tensor(np.where(valid,d,np.nan)); depth_K=tensor(dk)
        evidence=footprint_confidence(gm,gs,gq,depth_tensor,depth_K)
        from surface_evidence import surface_evidence
        evidence.update(surface_evidence(gm,gs,gq,depth_tensor,depth_K,
                        normal_map=tensor(normal_data) if normal_data is not None else None,
                        normal_uncertainty=tensor(normal_uncertainty) if normal_uncertainty is not None else None))
        from gpu_neighborhood import select_queries,neighborhood_evidence
        from operation_evidence import complexity,operation_evidence
        queries=select_queries(scores['visible_mass'],scores['weighted_residual'],complexity=complexity(evidence))
        # External/depth normals are visible-surface observations, not normals
        # of hidden Gaussians. Require visibility, center-depth agreement and
        # bounded axial support before associating those observations with a GS.
        front=(scores['visible_mass']>0)&evidence['footprint_bound_valid']&(evidence['surface_center_log_error']<=.03)&(evidence['relative_axial_support']<=.1)
        normal_sources={key:torch.where(front[:,None],evidence[key+'_normal'],float('nan')) for key in ('depth','external')}
        evidence['neighborhood_map_normal_eligible']=front
        evidence.update(neighborhood_evidence(gm,gs,gq,queries,normals=evidence['gs_normal'],normal_sources=normal_sources))
        evidence.update(operation_evidence(evidence,scores['visible_mass'],scores['weighted_residual']))
        priority=rank_candidates(evidence,scores['visible_mass'],scores['weighted_residual'])
        scores={k:cpu(v) for k,v in scores.items()}
        evidence={k:cpu(v) for k,v in evidence.items()}
        path=out/'contributions.npz'
        np.savez(path,ids=final['ids'],**scores,**evidence,priority=cpu(priority))
        contribution_report=dict(path=str(path),method='linear_rgb_gradient_alpha_mass',visible_count=int(np.count_nonzero(scores['visible_mass']>0)),total_mass=float(scores['visible_mass'].sum(dtype=np.float64)),footprint=dict(method='inverse_depth_plane_49_samples',depth_grid=[dw,dh],status_counts={name:int(np.count_nonzero(evidence['footprint_status']==code)) for code,name in STATUS.items()},positive_priority=int((priority>0).sum().item()),diagnostic_only=True),
            surface_evidence=dict(method='conservative_depth_pyramid_and_sparse_normal_evidence_v1',normal_map=normal_report,
                bounded_count=int(evidence['footprint_bound_valid'].sum()),camera_crossing_count=int(evidence['support_crosses_camera'].sum()),
                depth_normal_count=int(np.isfinite(evidence['depth_normal']).all(1).sum()),external_normal_count=int(np.isfinite(evidence['external_normal']).all(1).sum()),
                priority_is_legacy=True,diagnostic_only=True),
            neighborhood=dict(method='scale_binned_hash_pooled_distance_v1',query_limit=4096,candidate_budget=4096,queried_count=int(evidence['neighborhood_queried'].sum()),complete_count=int(evidence['neighborhood_complete'].sum()),diagnostic_only=True))
    report={k:result[k] for k in ('baseline','best','best_step','best_stage','history')}
    report.update(transaction=decision,transaction_head=str(out/'transaction'/'head.json'),accepted_metrics=json.loads((out/'transaction'/'head.json').read_text(encoding='utf-8'))['current'],optimizer_metrics_are_proposal=True,status='improved' if output else 'no_material_improvement',input=str(ply),output=str(output) if output else None,mode=mode,steps_per_stage=steps,render_size=[w,h],depth_size=depth_size,native_size=native_size,vertices=len(v),geometry_changed=False,rasterize_mode='antialiased' if antialias else 'classic',validation_device=device,peak_allocated_gib=peak_allocated()/2**30,peak_reserved_gib=peak_reserved()/2**30,note='Single-view metrics on fixed valid/clipped reference. No novel-view or metric accuracy claim. Antialiasing may differ in other renderers.')
    report.update(validation_transfer_bytes=resident.uploaded_bytes,visibility=contribution_report)
    atomic_report(out/'report.json',report)
    # Write a stable status pointer only after all artifacts are complete.
    pointer=Path(job).resolve()/'hd_refinement.json';atomic_report(pointer,{'status':report['status'],'report':str(out/'report.json'),'output':report['output']})
    print('SHARP2_REFINEMENT='+str(out),flush=True);return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--frame',default='000000');p.add_argument('--mode',choices=['color','coverage'],default='color');p.add_argument('--steps',type=int,default=12);p.add_argument('--max-mp',type=float,default=1.);p.add_argument('--antialias',action='store_true');p.add_argument('--visibility',action='store_true');p.add_argument('--normal-map',type=Path);a=p.parse_args();run(a.job,a.frame,a.mode,a.steps,a.max_mp,a.antialias,visibility=a.visibility,normal_map=a.normal_map)
if __name__=='__main__':main()

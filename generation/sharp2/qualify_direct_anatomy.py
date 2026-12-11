"""Export independent visible-surface Sapiens + RGB and optional DP2 ablation PLYs."""
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from sapiens_guidance import prepare
from audit_pointmap_camera import audit
from normal_input import load_aligned_normals
from direct_anatomy import build,export,valid_depth


def run(context,raw,output,*,maps=None,normals=None,stride=1,max_points=2_000_000,device='cpu',render=False,max_render_pixels=250_000,native_sharp=False,adaptive=False,structure=False,subject_mask=None):
    if (adaptive or structure) and subject_mask is None:raise ValueError("subject-only refinement requires --subject-mask (HD evidence.npz)")
    if (adaptive or structure) and stride not in (2,4,8,16):raise ValueError('adaptive refinement requires stride 2, 4, 8 or 16')
    context,raw,out=map(lambda x:Path(x).resolve(),(context,raw,output));r,image,K=load(context);job=Path(r['job']).resolve(); shape=tuple(r['target_hw'])
    if out.exists() or any(out==p or out.is_relative_to(p) for p in (job,context)):raise ValueError('new report directory outside producer/context required')
    paths={'context':context/'context.json','rgb':image,'raw':raw}
    if native_sharp:
        if not render:raise ValueError('native SHARP comparison requires --render')
        from native_reference import verify
        nr=verify(job,r['frame']);native=job/'native_reference'/f"{r['frame']}.ply"
        paths['native_ply']=native;paths['native_manifest']=native.with_suffix('.json')
    if maps is not None:
        maps=Path(maps).resolve(strict=True); paths.update(maps=maps,variant_report=maps.parent/'report.json',qualification=maps.parent.parent/'report.json')
    if normals is not None:paths['normals']=Path(normals).resolve(strict=True)
    if subject_mask is not None:paths['subject_mask']=Path(subject_mask).resolve(strict=True)
    hashes={k:digest(v) for k,v in paths.items()}
    guard=None
    if subject_mask is not None:
        from subject_density_guard import load_guard,protect_raster
        guard=load_guard(paths["subject_mask"],raw,image_sha256=hashes["rgb"],context_sha256=hashes["context"],shape=shape)
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.direct_anatomy/1',status='incomplete',reference_K=K.tolist(),grid_hw=list(shape),axes='x_right_y_down_z_forward',pixel_centers='integer',input_sha256=hashes,variants={},metric_validated=False,independent_view_validated=False,geometry_published=False)
    if guard is not None:report["subject_density_policy"]=guard.report()
    try:
        cam=audit(raw,image,float(K[0,0]));atomic_manifest(out/'camera.json',cam)
        if not cam['reprojection']['accepted']:
            report['status']='camera_rejected';return report
        prep=out/'prepared.npz';prepare(raw,image,prep,reference_K=K,device=device)
        with np.load(prep,allow_pickle=False) as d:
            z,alpha=d['depth'],d['alpha']; contract=json.loads(str(d['source_contract'].item()))
        if contract.get('adapter')!='sapiens2_transformers_v5.25_contract':raise ValueError('explicit Sapiens source required')
        with Image.open(image) as im: rgb=np.array(im.convert('RGB'))
        common=None; n=None
        if normals is not None:
            with np.load(normals,allow_pickle=False) as d:
                if str(d['context_sha256'].item())!=hashes['context'] or not np.allclose(d['reference_intrinsics'],K,rtol=1e-8,atol=1e-6):raise ValueError('normal camera mismatch')
            n,_,report['normal_source']=load_aligned_normals(normals,image,shape)
        variants={'sapiens_rgb':z}
        if maps is not None:
            q=json.loads(paths['qualification'].read_text());vr=json.loads(paths['variant_report'].read_text())
            if q['status']!='diagnostic_complete' or q['input_sha256']['context']!=hashes['context'] or q['input_sha256']['image']!=hashes['rgb'] or q['input_sha256']['pointmap']!=hashes['raw'] or vr['maps_sha256']!=hashes['maps']:raise ValueError('comparison provenance mismatch')
            with np.load(maps,allow_pickle=False) as d:
                if str(d['image_sha256'].item())!=hashes['rgb'] or not np.allclose(d['K'],K,rtol=1e-8,atol=1e-6) or not np.allclose(d['sapiens_unscaled'],z,rtol=1e-5,atol=1e-6,equal_nan=True) or not np.array_equal(d['alpha'],alpha):raise ValueError('comparison source mismatch')
                variants.update(sapiens_aligned=d['sapiens'],dp2_rgb=d['dp2'],hybrid_rgb=d['hybrid'])
            common=np.logical_and.reduce([valid_depth(a,alpha) for a in variants.values()]);report['common_depth_support_pixels']=int(common.sum());report['matched_support_note']='common valid input depth; tangent/grazing rejection may differ by variant';report['fusion_status']=vr['status'];report['relative_scale_applied']=vr['relative_scale_applied']
        # Keep independent Sapiens export on its own support; matched ablation uses common support.
        tasks=[('sapiens_rgb',z,None,None)]
        if n is not None: tasks.append(('sapiens_rgb_normals',z,None,n))
        if common is not None:tasks.extend((k+'_matched',v,common,n) for k,v in variants.items())
        aligned_pivot=float(np.median(variants['sapiens_aligned'][common])) if common is not None and common.any() and report['relative_scale_applied'] else None
        for name,depth,support,normal in tasks:
            data,stats=build(depth,alpha,rgb,K,normals=normal,support=support,stride=stride,max_points=max_points)
            folder=out/name;folder.mkdir(); path=folder/'surface.ply';export(path,data)
            # Pixel provenance enables exact comparison and later attachment.
            np.savez_compressed(folder/'samples.npz',uv=data['uv'],normal=data['normal'])
            stats.update(ply=str(path.relative_to(out)),ply_sha256=digest(path),samples_sha256=digest(folder/'samples.npz'),color_encoding='sRGB_SH0',scale_encoding='log',opacity_encoding='logit',quaternion='WXYZ',estimated_depth_scale=True)
            if render:
                from direct_anatomy_render import render_views
                stats['views']=render_views(data,K,shape,folder,max_pixels=max_render_pixels,pivot_z=aligned_pivot if name in ('sapiens_aligned_matched','dp2_rgb_matched','hybrid_rgb_matched') else None)
            if adaptive:
                from adaptive_direct import refine,opacity_retry_needed,attenuate_children
                from structure_direct import regional_gate
                refined,provenance,rr=refine(data,depth,alpha,rgb,K,stride=stride,max_points=max_points,support=support,normals=normal,subject_guard=guard)
                candidate=folder/'adaptive';candidate.mkdir();export(candidate/'surface.ply',refined)
                np.savez_compressed(candidate/'samples.npz',uv=refined['uv'],normal=refined['normal'],**provenance)
                rr.update(ply=str((candidate/'surface.ply').relative_to(out)),ply_sha256=digest(candidate/'surface.ply'),samples_sha256=digest(candidate/'samples.npz'),status='diagnostic_candidate')
                if render:
                    rr['views']=render_views(refined,K,shape,candidate,max_pixels=max_render_pixels,pivot_z=stats['views']['pivot_z'])
                    eval_alpha=np.where(guard.core & valid_depth(depth,alpha)&(support if support is not None else True),alpha,0)
                    rr['paired_gate']=protect_raster(regional_gate(folder,candidate,stats['views'],rr['views'],rgb,eval_alpha),folder,candidate,stats['views'],rr['views'],guard)
                    rr['preferred_diagnostic']='adaptive' if rr['paired_gate']['status']=='diagnostic_gate_passed' else 'baseline'
                    if rr['replaced_parents'] and opacity_retry_needed(rr['paired_gate']):
                        trial=candidate/'opacity_trial';trial.mkdir();trial_data=attenuate_children(refined,provenance)
                        export(trial/'surface.ply',trial_data)
                        tv=render_views(trial_data,K,shape,trial,max_pixels=max_render_pixels,pivot_z=stats['views']['pivot_z'])
                        tg=protect_raster(regional_gate(folder,trial,stats['views'],tv,rgb,eval_alpha),folder,trial,stats['views'],tv,guard)
                        rr['opacity_trial']=dict(factor=.9,ply=str((trial/'surface.ply').relative_to(out)),ply_sha256=digest(trial/'surface.ply'),samples_sha256=rr['samples_sha256'],views=tv,paired_gate=tg)
                        if tg['status']=='diagnostic_gate_passed':rr['preferred_diagnostic']='adaptive/opacity_trial'
                        atomic_manifest(trial/'report.json',rr['opacity_trial'])
                else:rr['paired_gate']=dict(status='not_run');rr['preferred_diagnostic']='baseline'
                atomic_manifest(candidate/'report.json',rr);stats['adaptive']=rr
            if structure:
                from structure_direct import refine_structure,regional_gate
                from adaptive_direct import opacity_retry_needed,attenuate_children
                refined,provenance,rr=refine_structure(data,depth,alpha,rgb,K,stride=stride,max_points=max_points,support=support,normals=normal,subject_guard=guard)
                candidate=folder/'structure';candidate.mkdir();export(candidate/'surface.ply',refined)
                np.savez_compressed(candidate/'samples.npz',uv=refined['uv'],normal=refined['normal'],**provenance)
                rr.update(ply=str((candidate/'surface.ply').relative_to(out)),ply_sha256=digest(candidate/'surface.ply'),samples_sha256=digest(candidate/'samples.npz'),status='diagnostic_candidate',preferred_diagnostic='baseline',paired_gate=dict(status='not_run'))
                if render:
                    rr['views']=render_views(refined,K,shape,candidate,max_pixels=max_render_pixels,pivot_z=stats['views']['pivot_z'])
                    eval_alpha=np.where(guard.core & valid_depth(depth,alpha)&(support if support is not None else True),alpha,0)
                    rr['paired_gate']=protect_raster(regional_gate(folder,candidate,stats['views'],rr['views'],rgb,eval_alpha),folder,candidate,stats['views'],rr['views'],guard)
                    accepted=[]
                    if rr['paired_gate']['status']=='diagnostic_gate_passed':accepted.append((rr['paired_gate']['source']['mse_after'],'structure'))
                    if rr['replaced_parents'] and opacity_retry_needed(rr['paired_gate']):
                        trial=candidate/'opacity_trial';trial.mkdir();trial_data=attenuate_children(refined,provenance)
                        export(trial/'surface.ply',trial_data)
                        tv=render_views(trial_data,K,shape,trial,max_pixels=max_render_pixels,pivot_z=stats['views']['pivot_z'])
                        tg=protect_raster(regional_gate(folder,trial,stats['views'],tv,rgb,eval_alpha),folder,trial,stats['views'],tv,guard)
                        rr['opacity_trial']=dict(factor=.9,ply=str((trial/'surface.ply').relative_to(out)),ply_sha256=digest(trial/'surface.ply'),samples_sha256=rr['samples_sha256'],views=tv,paired_gate=tg)
                        if tg['status']=='diagnostic_gate_passed':accepted.append((tg['source']['mse_after'],'structure/opacity_trial'))
                        atomic_manifest(trial/'report.json',rr['opacity_trial'])
                    if accepted:rr['preferred_diagnostic']=min(accepted)[1]
                atomic_manifest(candidate/'report.json',rr);stats['structure']=rr
                # Both proposals must pass the same regional gate, even when the
                # older adaptive branch passed its original global-only gate.
                candidates=[]
                if render:
                    for key,sub,record in [('structure',candidate,rr),('adaptive',folder/'adaptive',stats.get('adaptive'))]:
                        if record is None:continue
                        for label,path,entry in [(key,sub,record),(key+'/opacity_trial',sub/'opacity_trial',record.get('opacity_trial'))]:
                            if entry is None or 'views' not in entry:continue
                            g=protect_raster(regional_gate(folder,path,stats['views'],entry['views'],rgb,eval_alpha),folder,path,stats['views'],entry['views'],guard)
                            candidates.append(dict(candidate=label,gate=g))
                eligible=[(c['gate']['source']['mse_after'],c['candidate']) for c in candidates if c['gate']['status']=='diagnostic_gate_passed']
                stats['quality_comparison']=dict(preferred_diagnostic=min(eligible)[1] if eligible else 'baseline',candidates=candidates,policy='same native raster + regional RGB + alpha coverage; minimum source MSE among passing candidates',geometry_published=False)
            atomic_manifest(folder/'report.json',stats);report['variants'][name]=stats
        if native_sharp:
            from direct_anatomy_render import render_views
            from ply_audit import read_vertices,columns
            from scipy.special import expit
            from native_reference import verify
            verify(job,r['frame']);v,_=read_vertices(native,mmap=False)
            data=dict(means=columns(v,['x','y','z']),quats=columns(v,[f'rot_{i}' for i in range(4)]),scales=np.exp(columns(v,[f'scale_{i}' for i in range(3)])),opacities=expit(v['opacity']),srgb=np.clip(columns(v,[f'f_dc_{i}' for i in range(3)])*.28209479177387814+.5,0,1))
            folder=out/'native_sharp';folder.mkdir()
            report['native_sharp']=dict(source=str(native),source_sha256=hashes['native_ply'],scale_alignment='none; raw native SHARP geometry; shared pivot if aligned Sapiens available',views=render_views(data,K,shape,folder,max_pixels=max_render_pixels,pivot_z=aligned_pivot))
        if hashes!={k:digest(v) for k,v in paths.items()}:raise ValueError('source changed during export')
        report['status']='diagnostic_complete';return report
    except Exception as e:report.update(status='failed',error=str(e));raise
    finally:atomic_manifest(out/'report.json',report)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('context');p.add_argument('raw');p.add_argument('--output',required=True);p.add_argument('--maps');p.add_argument('--normals');p.add_argument('--stride',type=int,default=1);p.add_argument('--max-points',type=int,default=2_000_000);p.add_argument('--device',choices=('cpu','cuda'),default='cpu');p.add_argument('--render',action='store_true');p.add_argument('--native-sharp',action='store_true');p.add_argument('--adaptive',action='store_true');p.add_argument('--structure',action='store_true');p.add_argument('--subject-mask',help='exact HD matting evidence.npz used by pointmap');p.add_argument('--max-render-pixels',type=int,default=250000);a=p.parse_args();print(json.dumps(run(a.context,a.raw,a.output,maps=a.maps,normals=a.normals,stride=a.stride,max_points=a.max_points,device=a.device,render=a.render,max_render_pixels=a.max_render_pixels,native_sharp=a.native_sharp,adaptive=a.adaptive,structure=a.structure,subject_mask=a.subject_mask),indent=2,allow_nan=False))

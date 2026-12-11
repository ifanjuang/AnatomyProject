"""End-to-end validated synthetic-view completion for Sharp2 Dev10.

Input is a completed single-image Sharp2 anchor job plus an authoritative subject mask and
an already generated video (typically ComfyUI/MiniMax H3 Orbit). The controller performs:
CPU keyframe prescreen -> cached VGGT-Omega ranking -> conditional cached RoMa-Omega
validation -> DP2 + Direct-GS reconstruction only for accepted views -> conservative subject
propagation/SAM expansion -> metric pose-scale recovery -> transactional progressive fusion.

The real/base PLY is never modified. Unsupported novel surfaces are separated into
hypothesis.ply; they are never silently inserted into master.ply.
"""
from __future__ import annotations
import argparse,json,math,os,subprocess,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
from keyframe_analyzer import analyze
from two_pass_selector import prescreen,geometry_select
from vggt_provider import VGGTOmegaProvider,VGGTOmegaError
from vggt_cache import infer_cached
from vggt_geometry import native_intrinsics,load_geometry,scale_invariant_pose_metrics,confidence_summary
from roma_provider import RoMaOmegaProvider,RoMaOmegaError
from roma_cache import validate_cached
from subject_propagation import propagate
from subject_expand import expand
from pose_scale import solve as solve_pose_scale
from global_scene_scale import calibrate as calibrate_scene_scale, depth_consistency as global_depth_consistency, pose_from_global_scale
from progressive_fusion import run as run_fusion
from runtime_graph import RuntimeGraph

VIDEO_EXT={'.mp4','.mov','.mkv','.webm','.avi','.m4v'}


def atomic_json(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8');os.replace(tmp,p)


def resolve_video(video=None,generator_report=None):
    if video:
        p=Path(video).resolve()
        if not p.is_file():raise FileNotFoundError(p)
        return p
    if not generator_report:raise ValueError('Provide --video or --generator-report')
    data=json.loads(Path(generator_report).read_text(encoding='utf-8'));arts=data.get('artifacts') or []
    found=[]
    for a in arts:
        q=a.get('local_path') if isinstance(a,dict) else None
        if q:
            p=Path(q).resolve()
            if p.is_file() and p.suffix.lower() in VIDEO_EXT:found.append(p)
    if len(found)!=1:raise ValueError(f'Generator report must resolve exactly one video; found {len(found)}. Use --video explicitly.')
    return found[0]


def job_assets(job,base_ply=None):
    job=Path(job).resolve();meta_path=job/'animation.json'
    if not meta_path.is_file():raise FileNotFoundError(meta_path)
    meta=json.loads(meta_path.read_text(encoding='utf-8'));frames=meta.get('frames') or []
    if len(frames)!=1:raise ValueError('Synthetic completion requires a single-image anchor/candidate job')
    name=str(frames[0].get('name','000000'));image=job/'cache'/(name+'.png')
    if not image.is_file():raise FileNotFoundError(image)
    exported=job/'NPZ'/(name+'.npz');raw=job/'cache'/(name+'.npz')
    if exported.is_file():depth=exported;depth_scale=1.0
    elif raw.is_file():depth=raw;depth_scale=float(meta.get('metric_scale',1.0))
    else:raise FileNotFoundError(f'No DP2 depth artifact for {name}')
    if base_ply is not None:ply=Path(base_ply).resolve()
    else:
        ply=None;hd=job/'hd_refinement.json'
        if hd.is_file():
            try:
                h=json.loads(hd.read_text(encoding='utf-8'));q=h.get('output')
                if h.get('status')=='improved' and q and Path(q).is_file():ply=Path(q).resolve()
            except (OSError,ValueError,TypeError,json.JSONDecodeError):pass
        if ply is None:ply=job/'PLY'/(name+'.ply')
    if not Path(ply).is_file():raise FileNotFoundError(ply)
    return {'job':str(job),'frame':name,'image':str(image),'depth_npz':str(Path(depth).resolve()),'depth_scale':float(depth_scale),
            'ply':str(Path(ply).resolve()),'metric_scale':float(meta.get('metric_scale',1.0)),'near':float(meta.get('near') or 0),
            'far':float(meta.get('far') or 0),'meta':meta}


def _depth_shape(npz):
    with np.load(npz) as f:d=np.asarray(f['depth'])
    if d.ndim!=2:raise ValueError('DP2 depth must be 2D')
    return d.shape


def _save_mask(path,mask):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(np.asarray(mask,bool).astype(np.uint8)*255).save(p);return p


def _best_effort(fn):
    try:return fn()
    except Exception:return None


def _borderline_roma(report):
    return int(report.get('match_count',0))>=40 and float(report.get('inlier_ratio',0))>=.35 and float(report.get('candidate_coverage',0))>=.07


def run_sharp_candidate(image,parent,*,focal,model='h',precision='auto',sampling='surface',point_budget=2500000,max_mp=0.,near=0.,far=0.,runtime_cache=None,
                        sam_model='facebook/sam-vit-base',sam_revision=None,semantic_resolution=768):
    parent=Path(parent);parent.mkdir(parents=True,exist_ok=True);log=parent/'sharp2.log'
    cmd=[sys.executable,'-X','faulthandler','-u',str(Path(__file__).with_name('engine.py')),str(Path(image).resolve()),
         '--output='+str(parent.resolve()),'--quality=direct','--model='+str(model),'--precision='+str(precision),'--formats=PLY,NPZ,RGB',
         '--sampling='+str(sampling),'--point-budget='+str(int(point_budget)),'--semantic=sam','--sam-model='+str(sam_model),
         '--semantic-resolution='+str(int(semantic_resolution)),'--focal='+str(float(focal)),'--max-mp='+str(float(max_mp)),
         '--near='+str(float(near)),'--far='+str(float(far)),'--background=off','--metric-scale=1','--refine=0']
    if runtime_cache:cmd.append('--runtime-cache='+str(Path(runtime_cache).resolve()))
    if sam_revision:cmd.append('--sam-revision='+str(sam_revision))
    created=None
    with log.open('w',encoding='utf-8',errors='replace') as lf:
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        assert p.stdout is not None
        for line in p.stdout:
            lf.write(line);lf.flush()
            if line.startswith('SHARP2_JOB='):created=line.split('=',1)[1].strip()
        code=p.wait()
    if code or not created:raise RuntimeError(f'Sharp2 candidate reconstruction failed ({code}); see {log}')
    q=Path(created).resolve()
    if not q.is_dir():raise RuntimeError(f'Sharp2 reported missing candidate job: {q}')
    return q


def _read_json(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def _load_back_anchor(path):
    if not path:return None
    p=Path(path).resolve();data=_read_json(p)
    if not data.get('approved') or data.get('status')!='approved':raise ValueError('Back Anchor report is not approved')
    validation=Path(data.get('validation') or '')
    if not validation.is_file() or not _read_json(validation).get('accepted'):raise ValueError('Back Anchor validation is missing or rejected')
    image=Path(data.get('generated_image') or '').resolve();mask=Path(data.get('generated_mask') or '').resolve()
    if not image.is_file() or not mask.is_file():raise FileNotFoundError('Back Anchor image/mask missing')
    return {'report':str(p),'image':str(image),'mask':str(mask),'validation':str(validation)}


def run(args):
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    graph=RuntimeGraph(out/'runtime-graph.json');report={'status':'running','started_unix':time.time(),'views':[]}
    try:
        anchor=job_assets(args.anchor_job,args.base_ply);video=resolve_video(args.video,args.generator_report);back=_load_back_anchor(args.back_anchor_report)
        report.update(anchor=anchor,video=str(video),back_anchor=back)
        if not Path(args.anchor_subject_mask).is_file():raise FileNotFoundError(args.anchor_subject_mask)
        # 1. CPU-only prescreen.
        km=analyze(anchor['image'],video,out/'frames',args.stride,args.max_frames)
        pre=prescreen(km,args.prescreen_limit);atomic_json(out/'pass1.json',pre)
        if not pre['selected']:
            report.update(status='no_candidate_after_prescreen');atomic_json(out/'completion-report.json',report);return report
        # 2. VGGT common scene frame. In dual-anchor mode the approved rear anchor is included
        # in the same forward pass, but it is never itself treated as a fusion candidate.
        vg=VGGTOmegaProvider(args.vggt_url,args.worker_timeout);roma=RoMaOmegaProvider(args.roma_url,args.worker_timeout)
        vg.health();roma.health();_best_effort(roma.offload);_best_effort(vg.load)
        vg_images=[Path(anchor['image'])]+[Path(x['image']) for x in pre['selected']]
        back_index=None
        if back:
            bp=Path(back['image'])
            if bp not in vg_images:back_index=len(vg_images);vg_images.append(bp)
            else:back_index=vg_images.index(bp)
        vgres=infer_cached(vg,vg_images,out/'vggt',cache_root=args.cache,image_resolution=args.vggt_resolution,mode=args.vggt_mode,runtime_graph=graph)
        # A visually approved Back Anchor is only promoted to geometry reference if VGGT
        # also places it in the true rear sector with usable depth support. Otherwise we
        # fail closed to the original front-only policy rather than trusting a fake 180.
        if back and back_index is not None:
            gg=load_geometry(vgres['geometry_npz']);bm=scale_invariant_pose_metrics(gg['extrinsics'],gg['depth'],0)[back_index];bc=confidence_summary(gg['depth_conf'][back_index],gg['depth'][back_index])
            back_gate={'rotation_deg':float(bm['rotation_deg']),'forward_angle_deg':float(bm['forward_angle_deg']),'depth_confidence':bc,
                       'accepted':bool(args.back_anchor_min_rotation<=float(bm['rotation_deg'])<=args.back_anchor_max_rotation and float(bc['valid_fraction'])>=args.min_vggt_valid)}
            report['back_anchor_vggt_gate']=back_gate;atomic_json(out/'back-anchor-vggt-gate.json',back_gate)
            if not back_gate['accepted']:
                back=None;back_index=None
        max_rotation=args.back_anchor_max_rotation if back else args.max_rotation
        geo=geometry_select(pre,vgres['geometry_npz'],vgres['cameras_json'],args.view_limit,max_rotation,args.min_vggt_valid,
                            dual_anchor=bool(back),calibration_max_rotation=args.scale_calibration_max_rotation,rear_min_rotation=args.back_anchor_switch_rotation)
        if back:geo['back_anchor_geometry_index']=back_index
        atomic_json(out/'pass2.json',geo);_best_effort(vg.offload)
        if not geo['selected']:
            report.update(status='no_candidate_after_vggt',vggt=vgres);atomic_json(out/'completion-report.json',report);return report

        # 3. Dense RoMa validation. Front hemisphere is tied to the real photo; rear
        # hemisphere is tied to the independently approved Back Anchor. Around the seam
        # we allow one fallback reference, but never accept an unvalidated reference.
        _best_effort(roma.load);validated=[]
        for n,c in enumerate(geo['selected']):
            view_id=f'view-{n:02d}-f{int(c.get("frame_index",n)):08d}';rot=float(c.get('rotation_deg',0))
            refs=[]
            if back and rot>=args.back_anchor_switch_rotation:
                refs=[('back',back['image'],back['mask'])]
                if abs(rot-args.back_anchor_switch_rotation)<=args.dual_anchor_overlap:refs.append(('front',anchor['image'],str(Path(args.anchor_subject_mask).resolve())))
            else:
                refs=[('front',anchor['image'],str(Path(args.anchor_subject_mask).resolve()))]
                if back and abs(rot-args.back_anchor_switch_rotation)<=args.dual_anchor_overlap:refs.append(('back',back['image'],back['mask']))
            chosen=None;attempts=[]
            for ref_name,ref_image,ref_mask in refs:
                rd=out/'roma'/view_id/ref_name/'fast'
                rr=validate_cached(roma,ref_image,c['image'],rd,cache_root=args.cache,setting=args.roma_setting,samples=args.roma_samples,map_resolution=args.roma_map_resolution,runtime_graph=graph)
                rmeta=_read_json(rr['report_json']);used=args.roma_setting
                if not rr.get('accepted') and args.roma_escalate and args.roma_setting!='precise' and _borderline_roma(rmeta):
                    rd=out/'roma'/view_id/ref_name/'precise';rr=validate_cached(roma,ref_image,c['image'],rd,cache_root=args.cache,setting='precise',samples=max(args.roma_samples,5000),map_resolution=args.roma_map_resolution,runtime_graph=graph);rmeta=_read_json(rr['report_json']);used='precise'
                attempts.append({'reference':ref_name,'accepted':bool(rr.get('accepted')),'setting':used,'metrics':rmeta})
                if rr.get('accepted'):
                    chosen=dict(c,view_id=view_id,roma_setting=used,roma_report=rr['report_json'],roma_dense=rr['dense_npz'],roma_accepted=True,
                                roma_reference=ref_name,roma_reference_image=str(Path(ref_image).resolve()),roma_reference_mask=str(Path(ref_mask).resolve()))
                    break
            report['views'].append({'view_id':view_id,'image':c['image'],'stage':'roma','accepted':chosen is not None,'rotation_deg':rot,'attempts':attempts})
            if chosen is not None:validated.append(chosen)
        _best_effort(roma.offload)
        if not validated:
            report.update(status='no_candidate_after_roma');atomic_json(out/'validated_views.json',[]);atomic_json(out/'completion-report.json',report);return report
        atomic_json(out/'validated_views.json',validated)

        # Reconstruct a dense-validated candidate and propagate the subject from the same
        # reference used by RoMa. The function intentionally does not decide metric pose.
        def reconstruct(c):
            vi=int(c['geometry_index']);intr=native_intrinsics(vgres['cameras_json'],vi);W,H=intr['image_size'];cxoff,cyoff=intr['center_offset_px']
            if intr['anisotropy']>args.max_focal_anisotropy or abs(cxoff)>args.max_principal_offset*W or abs(cyoff)>args.max_principal_offset*H:
                raise ValueError('unsupported_offcenter_or_anisotropic_intrinsics')
            croot=out/'candidate-jobs'/c['view_id']
            job=run_sharp_candidate(c['image'],croot,focal=intr['focal_px'],model=args.candidate_model,precision=args.candidate_precision,
                sampling=args.candidate_sampling,point_budget=args.point_budget,max_mp=args.candidate_max_mp,near=anchor['near'],far=anchor['far'],runtime_cache=args.cache,
                sam_model=args.sam_model,sam_revision=args.sam_revision,semantic_resolution=args.semantic_resolution)
            ca=job_assets(job);h,w=_depth_shape(ca['depth_npz'])
            seed,seed_report=propagate(c['roma_reference_mask'],c['roma_dense'],(w,h),args.subject_overlap,args.subject_erode)
            seed_path=_save_mask(out/'subjects'/c['view_id']/'seed.png',seed);atomic_json(seed_path.with_suffix('.json'),seed_report)
            sam=job/'semantic'/(ca['frame']+'.sam.npz');subject_path=out/'subjects'/c['view_id']/'subject.png'
            if sam.is_file():
                subject,subject_report=expand(seed_path,sam,(w,h),erode_pixels=args.subject_erode);_save_mask(subject_path,subject);atomic_json(subject_path.with_suffix('.json'),subject_report)
            else:
                _save_mask(subject_path,seed);atomic_json(subject_path.with_suffix('.json'),{'sam':'unavailable','output_pixels':int(seed.sum())})
            with Image.open(subject_path) as _im:_subject_pixels=int((np.asarray(_im.convert('L'))>=128).sum())
            if _subject_pixels<args.min_subject_pixels:raise ValueError('propagated subject is too small')
            return ca,subject_path,intr,job

        # 4a. Front-reference candidates retain the strongest Dev10.3 metric solve. Their
        # accepted translation scales also calibrate the one common VGGT scene scale.
        fusion_candidates=[];front_pose_reports=[];rear=[]
        for c in validated:
            if c['roma_reference']!='front':rear.append(c);continue
            try:
                ca,subject_path,intr,job=reconstruct(c);vi=int(c['geometry_index'])
                ps=solve_pose_scale(anchor['image'],c['image'],anchor['depth_npz'],ca['depth_npz'],c['roma_dense'],vgres['geometry_npz'],0,vi,
                                    anchor_metric_scale=anchor['depth_scale'],candidate_metric_scale=ca['depth_scale'])
                ps_path=out/'pose-scale'/(c['view_id']+'.json');atomic_json(ps_path,ps);accepted=bool(ps.get('accepted'))
                report['views'].append({'view_id':c['view_id'],'stage':'metric_pose_front','accepted':accepted,'metrics':ps,'intrinsics':intr,'job':str(job)})
                if not accepted:continue
                front_pose_reports.append(ps)
                fusion_candidates.append({'view_id':c['view_id'],'image':c['image'],'ply':ca['ply'],'depth_npz':ca['depth_npz'],'metric_scale':ca['depth_scale'],
                                          'subject_mask':str(subject_path),'roma_report':c['roma_report'],'roma_dense':c['roma_dense'],'pose_scale':str(ps_path),'sharp_job':str(job),'roma_reference':'front'})
            except Exception as exc:
                report['views'].append({'view_id':c['view_id'],'stage':'candidate_reconstruction_front','accepted':False,'reason':type(exc).__name__,'message':str(exc)})
                if args.fail_fast:raise
        calibration=calibrate_scene_scale(front_pose_reports,min_count=2);atomic_json(out/'global-scene-scale.json',calibration);report['global_scene_scale']=calibration

        # 4b. Rear-reference views are not forced to match the real front photograph. They
        # use the globally calibrated VGGT transform, but must independently agree with DP2
        # depth in their own subject region before any Gaussian is admitted.
        for c in rear:
            try:
                if not calibration.get('accepted'):
                    report['views'].append({'view_id':c['view_id'],'stage':'metric_pose_rear','accepted':False,'reason':'global_scene_scale_unavailable'});continue
                ca,subject_path,intr,job=reconstruct(c);vi=int(c['geometry_index'])
                dc=global_depth_consistency(ca['depth_npz'],ca['depth_scale'],subject_path,vgres['geometry_npz'],vgres['cameras_json'],vi,calibration['meters_per_vggt_unit'])
                ps=pose_from_global_scale(vgres['geometry_npz'],0,vi,calibration,dc);ps_path=out/'pose-scale'/(c['view_id']+'.json');atomic_json(ps_path,ps)
                accepted=bool(ps.get('accepted'));report['views'].append({'view_id':c['view_id'],'stage':'metric_pose_rear','accepted':accepted,'metrics':ps,'intrinsics':intr,'job':str(job),'roma_reference':'back'})
                if not accepted:continue
                fusion_candidates.append({'view_id':c['view_id'],'image':c['image'],'ply':ca['ply'],'depth_npz':ca['depth_npz'],'metric_scale':ca['depth_scale'],
                                          'subject_mask':str(subject_path),'roma_report':c['roma_report'],'roma_dense':c['roma_dense'],'pose_scale':str(ps_path),'sharp_job':str(job),'roma_reference':'back'})
            except Exception as exc:
                report['views'].append({'view_id':c['view_id'],'stage':'candidate_reconstruction_rear','accepted':False,'reason':type(exc).__name__,'message':str(exc)})
                if args.fail_fast:raise
        if not fusion_candidates:
            report.update(status='no_candidate_after_metric_validation');atomic_json(out/'completion-report.json',report);return report
        # 5. Transactional fusion; no synthetic point can mutate the base prefix.
        fm={'base_ply':anchor['ply'],'anchor_depth_npz':anchor['depth_npz'],'anchor_metric_scale':anchor['depth_scale'],'anchor_subject_mask':str(Path(args.anchor_subject_mask).resolve()),
            'near':anchor['near'],'far':anchor['far'],'candidates':fusion_candidates,'back_anchor':back,'global_scene_scale':calibration}
        atomic_json(out/'fusion-manifest.json',fm);fusion=run_fusion(out/'fusion-manifest.json',out/'fusion',args.min_local_confidence,not args.no_hypothesis)
        report.update(status='completed',fusion=fusion,accepted_views=len(fusion_candidates),finished_unix=time.time());atomic_json(out/'completion-report.json',report);return report
    except Exception as exc:
        report.update(status='failed',error=type(exc).__name__,message=str(exc),finished_unix=time.time());atomic_json(out/'completion-report.json',report);raise


def parser():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('anchor_job');p.add_argument('anchor_subject_mask');p.add_argument('output');p.add_argument('--base-ply');g=p.add_mutually_exclusive_group(required=True);g.add_argument('--video');g.add_argument('--generator-report')
    p.add_argument('--cache',required=True,help='Shared content-addressed runtime cache root');p.add_argument('--vggt-url',default='http://127.0.0.1:8790');p.add_argument('--roma-url',default='http://127.0.0.1:8791');p.add_argument('--worker-timeout',type=float,default=1200.)
    p.add_argument('--stride',type=int,default=6);p.add_argument('--max-frames',type=int,default=300);p.add_argument('--prescreen-limit',type=int,default=12);p.add_argument('--view-limit',type=int,default=4,choices=range(1,5));p.add_argument('--max-rotation',type=float,default=70.);p.add_argument('--min-vggt-valid',type=float,default=.25);p.add_argument('--vggt-resolution',type=int,default=512,choices=[256,416,512]);p.add_argument('--vggt-mode',choices=['balanced','max_size'],default='balanced')
    p.add_argument('--back-anchor-report',help='Approved back-anchor-report.json enabling dual-anchor 360 validation');p.add_argument('--back-anchor-min-rotation',type=float,default=145.);p.add_argument('--back-anchor-max-rotation',type=float,default=180.);p.add_argument('--back-anchor-switch-rotation',type=float,default=105.);p.add_argument('--dual-anchor-overlap',type=float,default=18.);p.add_argument('--scale-calibration-max-rotation',type=float,default=70.)
    p.add_argument('--roma-setting',choices=['turbo','fast','base','precise'],default='fast');p.add_argument('--roma-samples',type=int,default=5000);p.add_argument('--roma-map-resolution',type=int,default=256);p.add_argument('--no-roma-escalate',dest='roma_escalate',action='store_false');p.set_defaults(roma_escalate=True)
    p.add_argument('--candidate-model',choices=['s','b','l','h'],default='h');p.add_argument('--candidate-precision',choices=['auto','bf16','fp16','fp32'],default='auto');p.add_argument('--candidate-sampling',choices=['adaptive','uniform','surface','surface-native'],default='surface');p.add_argument('--point-budget',type=int,default=2500000);p.add_argument('--candidate-max-mp',type=float,default=0.)
    p.add_argument('--sam-model',default='facebook/sam-vit-base');p.add_argument('--sam-revision');p.add_argument('--semantic-resolution',type=int,default=768);p.add_argument('--subject-overlap',type=float,default=.55);p.add_argument('--subject-erode',type=int,default=2);p.add_argument('--min-subject-pixels',type=int,default=64)
    p.add_argument('--max-focal-anisotropy',type=float,default=.10);p.add_argument('--max-principal-offset',type=float,default=.03);p.add_argument('--min-local-confidence',type=float,default=.35);p.add_argument('--no-hypothesis',action='store_true');p.add_argument('--fail-fast',action='store_true')
    return p

def main(argv=None):
    a=parser().parse_args(argv)
    if not 1<=a.prescreen_limit<=64 or not 1<=a.roma_samples<=20000 or a.point_budget<1:raise SystemExit('invalid selection/matching/budget parameters')
    if not 120<=a.back_anchor_min_rotation<a.back_anchor_max_rotation<=180 or not 60<=a.back_anchor_switch_rotation<=150 or not 0<=a.dual_anchor_overlap<=45 or not 5<=a.scale_calibration_max_rotation<=90:raise SystemExit('invalid dual-anchor parameters')
    try:r=run(a);print(json.dumps({'status':r['status'],'output':str(Path(a.output).resolve()),'fusion':r.get('fusion')},indent=2));return 0 if r['status']=='completed' else 3
    except (OSError,ValueError,RuntimeError,VGGTOmegaError,RoMaOmegaError) as e:print(f'ERROR: {e}');return 2
if __name__=='__main__':raise SystemExit(main())

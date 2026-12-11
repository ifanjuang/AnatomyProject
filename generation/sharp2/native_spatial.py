"""Opt-in native raster evidence and screened depth proposal. No geometry publication.

The raster channels encode conditional moments of log camera-centre Z and
layer-0 contribution, not RGB appearance, front depth or calibrated uncertainty.
The producer job remains immutable. No model inference, no topology edits.
"""
import argparse
import json
import math
from pathlib import Path
import time

import numpy as np
import torch

from camera_contract import intrinsics
from cross_source import depth_agreement
from geometry_evidence import DepthObservation, propose
from metric_artifacts import atomic_manifest
from metric_integrity import digest

MAX_PIXELS = 1_100_000
ALPHA_MIN = .9
LOG_SPREAD_MAX = .05
MIN_PRIOR_COVERAGE = .15
MIN_SPATIAL_REGIONS = 4


@torch.no_grad()
def moments(p, q, s, o, grid, focal, hw, backend):
    """Use linear compositing of encoded scalars, identical camera for every layer."""
    h,w=hw
    if (len(grid)!=3 or math.prod(grid)!=len(p) or p.shape!=(len(p),3) or
        q.shape!=(len(p),4) or s.shape!=p.shape or o.shape!=(len(p),) or
        not all(bool(torch.isfinite(t).all()) for t in (p,q,s,o)) or
        not bool((p[:,2]>1e-6).all()&(s>0).all()&(o>=0).all()&(o<=1).all()) or
        not bool(((q.norm(dim=1)-1).abs()<1e-4).all())):
        raise ValueError('invalid native moment geometry')
    # Center log depth for numerical stability. The first channel can be signed;
    # direct gsplat colors are linear features, not gamma/clamped RGB.
    logz=p[:,2].log(); origin=logz.median(); l=logz-origin
    layer=torch.zeros_like(l);layer[:grid[1]*grid[2]]=1.
    c=torch.stack((l,l.square(),layer),dim=1).contiguous()
    # SHARP PLY K has half-pixel centres; gsplat samples at i+.5.
    K=torch.as_tensor(intrinsics(focal,hw),device=p.device,dtype=p.dtype)
    K[:2,2]+=.5
    rgb,alpha,_=backend(p,q,s,o,c,torch.eye(4,device=p.device,dtype=p.dtype)[None],K[None],w,h,
        render_mode='RGB',near_plane=1e-6,packed=True,rasterize_mode='classic')
    if rgb.shape!=(1,h,w,3) or alpha.shape!=(1,h,w,1):raise ValueError('invalid moment raster shape')
    a=alpha[0,...,0];v=rgb[0]
    if not bool(torch.isfinite(v).all()&torch.isfinite(a).all()&(a>=0).all()&(a<=1.00001).all()):
        raise ValueError('invalid moment raster values')
    covered=a>1e-6
    cond=v/a.clamp_min(1e-6)[...,None]
    mean,second,share=cond.unbind(-1)
    var=second-mean.square()
    # Small negative variance from fp32 accumulation is tolerated; large
    # inconsistencies indicate an invalid feature-compositing contract.
    tol=2e-5*(1+second.abs()+mean.square())
    if bool((covered&((var < -tol)|(share < -1e-4)|(share>1.0001))).any()):
        raise ValueError('moment raster violates variance or layer mass bounds')
    std=var.clamp_min(0).sqrt(); z=(mean+origin).exp()
    if not bool((~covered|(torch.isfinite(z)&(z>0))).all()):raise ValueError('invalid rendered log-depth')
    # Bound numerical cancellation as well as depth mixing. Unknown stays NaN.
    support=(a>=ALPHA_MIN)&(std<=LOG_SPREAD_MAX)&(tol<=LOG_SPREAD_MAX**2/4)
    nan=float('nan')
    return dict(alpha=a.clamp(0,1),depth=torch.where(covered,z,nan),
        log_std=torch.where(covered,std,nan),layer0_share=torch.where(covered,share.clamp(0,1),nan),support=support)



@torch.no_grad()
def probe_moment_contract(backend,device):
    """Analytic signed-channel blend: required on the actual native backend."""
    p=torch.tensor([[0.,0.,1.],[0.,0.,2.],[0.,0.,4.]],device=device)
    q=torch.tensor([[1.,0.,0.,0.]]*3,device=device)
    s=p[:,2,None].expand(-1,3).contiguous()*.1
    o=torch.tensor([.6,.7,.9],device=device)
    r=moments(p,q,s,o,[3,1,1],10.,(3,3),backend)
    weights=np.array([.6,.4*.7,.4*.3*.9]);a=weights.sum();weights/=a
    logs=np.log([1.,2.,4.]);mean=float(weights@logs)
    expected=dict(alpha=float(a),depth=math.exp(mean),log_std=float(np.sqrt(weights@((logs-mean)**2))),layer0_share=float(weights[0]))
    measured={k:float(r[k][1,1]) for k in expected}
    if any(not math.isclose(measured[k],v,rel_tol=2e-3,abs_tol=2e-4) for k,v in expected.items()):
        raise RuntimeError(f'Native signed feature raster contract failed: {measured} vs {expected}')
    return dict(status='passed',expected=expected,measured=measured)

def _stats(x):
    x=x[torch.isfinite(x)]
    if not x.numel():return dict(count=0,median=None,p95=None,p99=None)
    # Exact quantile (bounded 1.1 MP); use float64 CPU to avoid CUDA quantile limits.
    q=np.quantile(x.detach().cpu().numpy(),[.5,.95,.99]).tolist()
    return dict(count=int(x.numel()),median=q[0],p95=q[1],p99=q[2])


@torch.no_grad()
def compare(native, grade, prior, K, sha, *, solve=False):
    """Fixed native support; never confuse high opacity with a measured surface."""
    valid=torch.isfinite(prior)&(prior>0)
    support=native['support']
    fixed=support&valid
    agreement=depth_agreement(prior,native['depth'],support.to(prior.dtype))
    scale=agreement.get('relative_scale')
    coverage=float(fixed.sum())/max(1,int(valid.sum()))
    admitted=bool(agreement['accepted'] and coverage>=MIN_PRIOR_COVERAGE and agreement['eligible_regions']>=MIN_SPATIAL_REGIONS)
    nd=native['depth'];gd=grade['depth']; common=fixed&grade['support']
    def errors(z,mask):return _stats((z[mask].log()-prior[mask].log()).abs())
    report=dict(method='conditional_log_center_z_moments',metric_validated=False,
        independent_view_validated=False,front_surface_validated=False,
        depth_semantics='exp of contribution-weighted mean log centre Z; ignores individual axial covariance',
        support_semantics='heuristic alpha and between-centre dispersion; not measured surface visibility',
        thresholds=dict(alpha_min=ALPHA_MIN,log_std_max=LOG_SPREAD_MAX,min_prior_coverage=MIN_PRIOR_COVERAGE,min_spatial_regions=MIN_SPATIAL_REGIONS),
        prior_pixels=int(valid.sum()),native_support=int(support.sum()),fixed_pairs=int(fixed.sum()),
        grade_common_pairs=int(common.sum()),grade_lost_support=int((fixed&~common).sum()),
        native_non_layer0_share=_stats(1-native['layer0_share'][fixed]),
        grade_non_layer0_share=_stats(1-grade['layer0_share'][common]),
        agreement=agreement,scale_candidate_admitted=admitted,prior_coverage=coverage,
        scale_gate_reason='admitted' if admitted else ('insufficient_scene_coverage' if agreement['accepted'] else agreement['reason']),
        errors_fixed_native=dict(native=errors(nd,fixed)),
        errors_common=dict(native=errors(nd,common),grade=errors(gd,common)),
        solver=dict(guidance_applied=False,reason='not_requested' if not solve else 'scale_gate_rejected'))
    maps={f'{name}_{key}':value for name,m in [('native',native),('grade',grade)] for key,value in m.items()}
    maps.update(fixed_support=fixed,common_support=common,prior=prior)
    if scale is not None:
        scaled=nd*scale
        report['errors_fixed_native']['scale_only']=errors(scaled,fixed)
        report['errors_common']['scale_only']=errors(scaled,common)
        maps['scale_only_log_error']=torch.where(fixed,scaled.log()-prior.log(),float('nan'))
        if solve and admitted:
            # This is an aligned producer raster, not an independent sensor.
            # Reuse the same graph/admission solver. It can still reject the
            # prior. Outside native support there is no reference surface.
            ref=torch.where(fixed,scaled,float('nan'))
            obs=DepthObservation('sealed-dp2','dp2','sealed_job_cache',sha,K,prior,fixed.to(prior.dtype),True)
            target,e,solver=propose(ref,K,sha,[obs],preset='preserve-detail')
            from multisource_job import transport_support
            from deformation_field import build
            admission=transport_support(e)
            maps.update(solver_reference=ref,solver_target=target,transport_admission=admission,
                        **build(ref,target,admission))
            report['solver']=solver
            report['evidence']=e['report']
            report['transport_full_support_pixels']=int((admission>=.999).sum())
            report['solver_role']='depth-grid candidate only; transport not executed'
    return report,maps


def run(job,output,*,solve=False,visibility=False,transport=False,regional=False,subject_mask=None,regional_perspective=False,perspective_preset='vr',perspective_max_pixels=250000,perspective_detail_pixels=0,perspective_attribution=False,coherent=False,sapiens=None,moge=None,device='cuda',backend=None):
    from native_reference import verify
    from refine_surface import reference
    from enhanced_ply import inspect
    from ply_audit import columns
    from raster_backend import RasterBackend
    if (coherent or sapiens is not None or moge is not None) and not regional:raise ValueError('coherent and external observations require regional mode')
    if subject_mask is not None and not regional:raise ValueError('subject mask requires regional mode')
    if regional_perspective and not regional:raise ValueError('in-memory perspective requires regional mode')
    if regional_perspective:
        from perspective_audit import view_plan
        view_plan(perspective_preset,max_pixels=perspective_max_pixels)
    if regional:transport=True
    if transport:solve=visibility=True
    job=Path(job).resolve(strict=True);out=Path(output).resolve()
    if out==job or out.is_relative_to(job):raise ValueError('output must be outside producer job')
    if device!='cuda' and backend is None:raise ValueError('native raster requires CUDA')
    if device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if float(meta.get('metric_scale',1))!=1 or meta.get('kind')!='image' or len(meta['frames'])!=1:
        raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name'];nr=verify(job,frame);h,w=nr['image_hw'];f=nr['focal_px'];grid=nr['grid_lhw']
    if h*w>MAX_PIXELS:raise ValueError('pilot limited to 1.1 MP')
    grade_path,v,*_=reference(job,frame,1.,enhanced=True);del v
    native_path=job/'native_reference'/(frame+'.ply');prior_path=job/'metric_artifacts'/(frame+'.npy')
    inputs=dict(native=native_path,grade=grade_path,prior=prior_path,image=job/'cache'/(frame+'.png'),
        geometry=job/'geometry_checks'/(frame+'.json'),native_manifest=job/'native_reference'/(frame+'.json'),
        metric_manifest=job/'metric_local.json',animation=job/'animation.json',cache=job/'cache/complete.json',
        depth_cache=job/'cache'/(frame+'.npz'))
    if subject_mask is not None:inputs['subject_mask']=Path(subject_mask).resolve(strict=True)
    for key,path in [('sapiens',sapiens),('moge',moge)]:
        if path is not None:inputs[key]=Path(path).resolve(strict=True)
    hashes={k:digest(p) for k,p in inputs.items()}
    row=json.loads(inputs['metric_manifest'].read_text(encoding='utf-8'))['views'][0]
    gr=json.loads(inputs['geometry'].read_text(encoding='utf-8'));r=gr['sharp_injection_scale']
    if (hashes['native']!=nr['ply_sha256'] or hashes['grade']!=row['sha256']['ply'] or
        hashes['prior']!=row['sha256']['depth'] or hashes['image']!=row['sha256']['image'] or
        r['status']!='passed' or r['method']!='native_composer_metric_grade' or r['grid_lhw']!=grid or
        r['native_reference']['sha256']!=hashes['native'] or gr['effective_gaussian_scale']!=1.):
        raise ValueError('invalid comparison provenance')
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.native_spatial/2',status='failed',input_sha256=hashes,job=str(job),frame=frame,
        transport_executed=False,geometry_published=False,transport_requested=transport,visibility_requested=visibility,metric_validated=False,independent_view_validated=False)
    start=time.perf_counter()
    try:
        if device=='cuda':torch.cuda.reset_peak_memory_stats()
        raster=backend if backend is not None else RasterBackend()
        report['backend']=raster.version
        report['moment_probe']=probe_moment_contract(raster,device) if backend is None else dict(status='injected_backend_not_native_qualified')
        def ten(x):return torch.as_tensor(np.array(x,copy=True),device=device,dtype=torch.float32)
        nv,_=inspect(native_path,f,w,h,mmap=False);gv,_=inspect(grade_path,f,w,h,mmap=False)
        if len(nv)!=len(gv) or len(nv)!=math.prod(grid):raise ValueError('native/grade row count mismatch')
        for key in ('f_dc_0','f_dc_1','f_dc_2','opacity'):
            if not np.allclose(nv[key],gv[key],rtol=1e-5,atol=1e-6):raise ValueError('native/grade appearance mismatch')
        for start_row in range(0,len(nv),65536):
            sl=slice(start_row,start_row+65536)
            a=columns(nv[sl],('x','y','z')).astype(np.float64);b=columns(gv[sl],('x','y','z')).astype(np.float64)
            if np.max(np.linalg.norm(a[:,:2]/a[:,2,None]-b[:,:2]/b[:,2,None],axis=1))*f>.5:
                raise ValueError('native/grade row ray mismatch')
        from multisource_job import G
        from enhanced_ply import to_linear
        def load(v):
            c=.5+.28209479177387814*columns(v,('f_dc_0','f_dc_1','f_dc_2'))
            if np.any((c<-1e-6)|(c>1+1e-6)):raise ValueError('invalid native color')
            return G(ten(columns(v,('x','y','z')))[None],ten(columns(v,('scale_0','scale_1','scale_2'))).exp()[None],
                ten(columns(v,('rot_0','rot_1','rot_2','rot_3')))[None],ten(to_linear(np.clip(c,0,1)))[None],ten(v['opacity']).sigmoid()[None])
        def render(g):
            result=moments(g.mean_vectors[0],g.quaternions[0],g.singular_values[0],g.opacities[0],grid,f,(h,w),raster)
            if visibility:
                from native_visibility import thickness
                result=thickness(g,result,f,(h,w),raster)
            return result
        prior=ten(np.load(prior_path,allow_pickle=False))
        if prior.shape!=(h,w):raise ValueError('prior grid mismatch')
        ng=load(nv);nm=render(ng)
        gg=load(gv);gm=render(gg);del gg,gv
        diagnostic,maps=compare(nm,gm,prior,ten(intrinsics(f,(h,w))),hashes['image'],solve=solve and not regional)
        report.update(diagnostic)
        if regional:
            from regional_proposal import propose as propose_regional
            subject=None
            if subject_mask is not None:
                from subject_isolation import mask_regions
                from subject_mask import read_aligned_mask
                subject=mask_regions(torch.as_tensor(read_aligned_mask(inputs['subject_mask'],inputs['image'],(h,w)),device=device))[0]
            observations,normal=[],None
            if sapiens is not None or moge is not None:
                from multisource_job import _sources
                observations,normal,source_reports=_sources(inputs.get('sapiens'),inputs.get('moge'),inputs['image'],intrinsics(f,(h,w)),prior,out,include_moge_normals=True)
                report['external_source_contracts']=source_reports
            rr,rm=propose_regional(nm['depth'],prior,maps['fixed_support'],ten(intrinsics(f,(h,w))),subject=subject,observations=observations,normal=normal,image_sha256=hashes['image'])
            report['regional_proposal']=rr
            report['solver']['reason']='regional_mode_separate_proposal'
            # No fallback to a global solver target in regional mode.
            for k in ('solver_reference','solver_target','transport_admission','delta_log_z','delta_du','delta_dv','deformation_valid'):maps.pop(k,None)
            maps.update(rm)
        del nm,gm
        if visibility:
            from native_visibility import masses,probe,MIN_MASS,MIN_ADMITTED_SHARE,MAX_RELATIVE_SIGMA,MAX_MIXED_SPREAD
            report['visibility_probe']=probe(raster,device)
            report['support_semantics']='heuristic alpha, centre dispersion and relative axial sigma; not a measured surface'
            report['depth_semantics']='exp of contribution-weighted mean log centre Z; axial covariance separately screened'
            report['visibility_thresholds']=dict(min_mass=MIN_MASS,min_admitted_share=MIN_ADMITTED_SHARE,max_relative_sigma=MAX_RELATIVE_SIGMA,max_mixed_spread=MAX_MIXED_SPREAD)
            rows=masses(ng,maps['fixed_support'],f,(h,w),raster)
            np.savez_compressed(out/'native_row_evidence.npz',**{k:v.detach().cpu().numpy() for k,v in rows.items()})
            report['row_evidence']=dict(path='native_row_evidence.npz',sha256=digest(out/'native_row_evidence.npz'),visible_rows=int((rows['total_mass']>=MIN_MASS).sum()),supported_rows=int(rows['allowed'].sum()),semantics='source-view linear feature contribution mass and relative axial sigma')
            del rows
        if transport:
            from native_transport import execute
            execute(ng,nv,grid,f,(h,w),raster,maps,report,inputs,hashes,out,frame,publish=backend is None and not regional,
                regional=regional,coherent=coherent,perspective_options=dict(preset=perspective_preset,max_pixels=perspective_max_pixels,detail_pixels=perspective_detail_pixels,attribute_rows=perspective_attribution) if regional_perspective else None)
        del nv,ng
        if any(digest(p)!=hashes[k] for k,p in inputs.items()):raise ValueError('source changed during raster audit')
        np.savez_compressed(out/'maps.npz',**{k:v.detach().cpu().numpy() for k,v in maps.items()})
        from spatial_grade_audit import _preview
        previews={}
        for name,limits in {'native_log_std':(0.,.10,.05),'grade_log_std':(0.,.10,.05),
                            'native_layer0_share':(0.,1.,.5),'grade_layer0_share':(0.,1.,.5),
                            'native_axial_sigma_relative_rms':(0.,.10,.05),'grade_axial_sigma_relative_rms':(0.,.10,.05),
                            'scale_only_log_error':(-.3,.3,0.)}.items():
            if name in maps:
                path=out/(name+'.png');_preview(maps[name].detach().cpu().numpy(),*limits).save(path)
                previews[name]=dict(file=path.name,sha256=digest(path),range=[limits[0],limits[1]],neutral=limits[2])
        if any(digest(p)!=hashes[k] for k,p in inputs.items()):raise ValueError('source changed during report publication')
        report.update(status='diagnostic_complete',maps_sha256=digest(out/'maps.npz'),previews=previews)
    except BaseException as exc:
        (out/'native_transport'/f'{frame}.ply').unlink(missing_ok=True)
        report['geometry_published']=False
        if 'native_transport' in report:report['native_transport'].update(status='failed',reason='publication_or_validation_failed');report['native_transport'].pop('path',None);report['native_transport'].pop('sha256',None)
        report['error']=str(exc);raise
    finally:
        report['elapsed_seconds']=time.perf_counter()-start
        if device=='cuda':report['peak_allocated_gib']=torch.cuda.max_memory_allocated()/2**30;report['peak_reserved_gib']=torch.cuda.max_memory_reserved()/2**30
        try:atomic_manifest(out/'report.json',report)
        except BaseException:
            (out/'native_transport'/f'{frame}.ply').unlink(missing_ok=True)
            raise
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--solve',action='store_true');p.add_argument('--visibility',action='store_true');p.add_argument('--transport',action='store_true');p.add_argument('--regional',action='store_true');p.add_argument('--subject-mask',type=Path);p.add_argument('--regional-perspective',action='store_true');p.add_argument('--perspective-preset',choices=('fast','enhanced','vr'),default='vr');p.add_argument('--perspective-max-pixels',type=int,default=250000);p.add_argument('--perspective-detail-pixels',type=int,default=0);p.add_argument('--perspective-attribution',action='store_true');p.add_argument('--coherent',action='store_true');p.add_argument('--sapiens',type=Path);p.add_argument('--moge',type=Path);a=p.parse_args()
    r=run(a.job,a.output,solve=a.solve,visibility=a.visibility,transport=a.transport,regional=a.regional,subject_mask=a.subject_mask,regional_perspective=a.regional_perspective,perspective_preset=a.perspective_preset,perspective_max_pixels=a.perspective_max_pixels,perspective_detail_pixels=a.perspective_detail_pixels,perspective_attribution=a.perspective_attribution,coherent=a.coherent,sapiens=a.sapiens,moge=a.moge)
    print('SHARP2_NATIVE_SPATIAL='+str(a.output.resolve()/'report.json'),flush=True)
    print(json.dumps({k:r[k] for k in ('status','fixed_pairs','grade_common_pairs','scale_candidate_admitted','solver','native_transport') if k in r},allow_nan=False),flush=True)

if __name__=='__main__':main()

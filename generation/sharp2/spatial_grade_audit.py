"""Read-only spatial diagnostics for an existing sealed native/Enhanced still.

No network inference, camera recovery or local warp. Optional uniform-scale
PLY is a separate comparison candidate. The centre proxy
is deliberately not treated as visible-surface evidence. Invalid samples stay
NaN. Maps and region summaries are diagnostic only, never admission weights.
"""
from pathlib import Path
import argparse
import json
import math
import re
import numpy as np
from PIL import Image
from sharp_metric_grade import fixed_prior_pairs, _quantiles, _paired_prior_audit
from metric_artifacts import atomic_manifest
from metric_integrity import digest


def diagnose(native, graded, prior, focal, *, tiles=8, min_pairs=128, min_coverage=.15,
             min_log_relief=.002, jump=.08):
    """Fixed support, equal-tile scale comparison and actual native-grid relief.

    The relief ratio is a finite difference along native LHW grid edges, not a
    singular value of the 3D deformation Jacobian. Compare only continuous
    native AND prior neighbours, with nonzero native relief. Count edges, not
    splats, and report missing support separately.
    """
    native=np.asarray(native);graded=np.asarray(graded);prior=np.asarray(prior)
    if (native.ndim!=4 or native.shape[-1]!=3 or native.shape!=graded.shape or
        min(native.shape[:3])<1 or prior.ndim!=2 or min(prior.shape)<2 or
        not math.isfinite(focal) or focal<=0 or type(tiles) is not int or not 1<=tiles<=16 or
        type(min_pairs) is not int or min_pairs<2 or not 0<min_coverage<=1 or not 0<min_log_relief<jump<=.25):
        raise ValueError('Invalid spatial audit input')
    if any(not np.isfinite(a).all() or not (a[...,2]>0).all() for a in (native,graded)):
        raise ValueError('Invalid centre coordinates')
    # Row provenance is part of the grade contract, not inferred by proximity.
    a=native[...,:2].astype(np.float64)/native[...,2,None]
    b=graded[...,:2].astype(np.float64)/graded[...,2,None]
    drift=float(np.max(np.linalg.norm(a-b,axis=-1))*focal)
    if drift>.5:raise ValueError('Native/grade row camera mismatch')
    native_ratio=native[...,2].astype(np.float64)/native[:1,...,2]
    grade_ratio=graded[...,2].astype(np.float64)/graded[:1,...,2]
    if float(np.max(np.abs(grade_ratio/native_ratio-1)))>2e-4:
        raise ValueError('Native/grade layer ratio mismatch')
    rows,pixels,ref,valid_count=fixed_prior_pairs(native,prior,focal)
    h,w=prior.shape; gh,gw=native.shape[1:3]
    z0=native[0,...,2].astype(np.float64).ravel();z1=graded[0,...,2].astype(np.float64).ravel()
    residual=np.log(z0[rows])-np.log(ref);candidate=np.log(z1[rows])-np.log(ref)
    if len(rows)<128:raise ValueError('Insufficient fixed centre correspondences')
    scale_log=-float(np.median(residual));baseline=residual+scale_log
    valid_prior=np.isfinite(prior)&(prior>1e-3)
    yy,xx=np.divmod(pixels,w); th=min(tiles,h);tw=min(tiles,w)
    regions=[];tile_offsets=[]
    for i in range(th):
        for j in range(tw):
            y0,y1=i*h//th,(i+1)*h//th;x0,x1=j*w//tw,(j+1)*w//tw
            n=int(valid_prior[y0:y1,x0:x1].sum());sel=(yy>=y0)&(yy<y1)&(xx>=x0)&(xx<x1);k=int(sel.sum())
            coverage=k/n if n else 0.
            offset=-float(np.median(residual[sel])) if k else None
            usable=bool(k>=min_pairs and coverage>=min_coverage)
            if usable:tile_offsets.append(offset)
            regions.append(dict(box_yxyx=[y0,x0,y1,x1],matched=k,valid_prior=n,coverage=coverage,
                log_scale=offset,usable_for_tile_median=usable,
                scale_only_abs_log_error=_quantiles(np.abs(baseline[sel])),
                grade_abs_log_error=_quantiles(np.abs(candidate[sel]))))
    tile_scale=float(np.median(tile_offsets)) if len(tile_offsets)>=2 else None
    maps={}
    def pixel_map(values):
        out=np.full(h*w,np.nan,np.float32);out[pixels]=values;return out.reshape(h,w)
    maps.update(native_log_error=pixel_map(residual),scale_only_log_error=pixel_map(baseline),
        grade_log_error=pixel_map(candidate),grade_minus_scale_abs_log_error=pixel_map(np.abs(candidate)-np.abs(baseline)),
        grade_log_radial_scale=pixel_map(np.log(z1[rows]/z0[rows])))
    if tile_scale is not None:maps['tile_scale_only_log_error']=pixel_map(residual+tile_scale)
    # Keep one representative native grid cell per sampled prior pixel. No
    # interpolation through unknown or discontinuous regions.
    ref_grid=np.full(gh*gw,np.nan);ref_grid[rows]=np.log(ref)
    ref_grid=ref_grid.reshape(gh,gw); a0=np.log(z0.reshape(gh,gw));b0=np.log(z1.reshape(gh,gw))
    relief={}
    for axis,name in [(1,'x'),(0,'y')]:
        da=np.diff(a0,axis=axis);db=np.diff(b0,axis=axis);dr=np.diff(ref_grid,axis=axis)
        ok=np.isfinite(dr)&(np.abs(dr)<jump)&(np.abs(da)<jump)&(np.abs(da)>=min_log_relief)
        ratio=np.full(da.shape,np.nan,np.float32);ratio[ok]=db[ok]/da[ok]
        vals=ratio[ok]; maps['native_grid_relief_ratio_'+name]=ratio
        relief[name]=dict(comparable_edges=int(ok.sum()),total_edges=int(ok.size),ratio=_quantiles(vals),
            near_flat_fraction=float(np.mean(np.abs(vals)<.05)) if vals.size else None,
            reversed_fraction=float(np.mean(vals<0)) if vals.size else None)
    report=dict(schema='sharp2.spatial_grade_audit/1',status='diagnostic',metric_validated=False,
        independent_view_validated=False,visibility_validated=False,role='fixed native centre proxy; no geometry acceptance',
        image_hw=[h,w],grid_lhw=list(native.shape[:3]),ray_drift_max_px=drift,
        paired=_paired_prior_audit(native,graded,prior,focal,pairs=(rows,pixels,ref,valid_count)),
        tile_scale=dict(tiles_hw=[th,tw],minimum_pairs=min_pairs,minimum_prior_coverage=min_coverage,
            eligible_tiles=len(tile_offsets),total_tiles=th*tw,pooled_scale=float(np.exp(scale_log)),
            equal_tile_scale=float(np.exp(tile_scale)) if tile_scale is not None else None,
            eligible_log_scale=_quantiles(tile_offsets),
            equal_tile_absolute_log_error=_quantiles(np.abs(residual+tile_scale)) if tile_scale is not None else None,
            regions=regions),
        relief=dict(method='native_grid_edge_log_depth_difference_ratio_not_Jacobian',min_log_relief=min_log_relief,
            jump=jump,axes=relief),map_nan_semantics='unsupported; never filled')
    return report,maps


def _preview(data,lo,hi,centre):
    """Fixed range blue/white/red; NaN transparent. Legend stored in JSON."""
    ok=np.isfinite(data);x=np.where(ok,data,centre)
    t=np.where(x<centre,(x-centre)/(centre-lo),(x-centre)/(hi-centre)).clip(-1,1)
    rgba=np.empty((*data.shape,4),np.uint8)
    rgba[...,0]=np.rint(255*(1+np.minimum(t,0))).astype(np.uint8)
    rgba[...,1]=np.rint(255*(1-np.abs(t))).astype(np.uint8)
    rgba[...,2]=np.rint(255*(1-np.maximum(t,0))).astype(np.uint8)
    rgba[...,3]=ok.astype(np.uint8)*255
    return Image.fromarray(rgba)


def run(job,frame,output,*,export_scale_only=False):
    """Validate producer artifacts first. Never modify the original job."""
    from native_reference import verify
    from refine_surface import reference
    from enhanced_ply import inspect,write_similarity
    from ply_audit import columns
    job=Path(job).resolve();out=Path(output).resolve()
    if not re.fullmatch(r'\d{6,}',frame):raise ValueError('Invalid frame name')
    if out==job or job in out.parents:
        raise ValueError('Diagnostic output must be outside the sealed job')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if float(meta.get('metric_scale',1))!=1.:raise ValueError('Spatial audit requires unscaled comparison job')
    nr=verify(job,frame);h,w=nr['image_hw'];f=nr['focal_px'];grid=nr['grid_lhw']
    grade_report=json.loads((job/'geometry_checks'/(frame+'.json')).read_text(encoding='utf-8'))
    r=grade_report['sharp_injection_scale']
    if (r['status']!='passed' or r['method']!='native_composer_metric_grade' or r['grid_lhw']!=grid or
        r['native_reference']['sha256']!=nr['ply_sha256'] or float(grade_report['effective_gaussian_scale'])!=1.):
        raise ValueError('Unsupported native/grade comparison provenance')
    # Existing Enhanced contract verifies image, metric cache and PLY digests.
    ply,v,_,_,_,_,_,_=reference(job,frame,1.,enhanced=True)
    native_path=job/'native_reference'/(frame+'.ply');prior_path=job/'metric_artifacts'/(frame+'.npy')
    inputs={'native':native_path,'grade':ply,'prior':prior_path,'geometry_report':job/'geometry_checks'/(frame+'.json')}
    hashes={k:digest(p) for k,p in inputs.items()}
    metric_row=json.loads((job/'metric_local.json').read_text(encoding='utf-8'))['views'][0]
    if hashes['native']!=nr['ply_sha256'] or hashes['grade']!=metric_row['sha256']['ply'] or hashes['prior']!=metric_row['sha256']['depth']:
        raise ValueError('Comparison input digest mismatch')
    nv,_=inspect(native_path,f,w,h,mmap=False)
    if len(v)!=len(nv) or len(nv)!=math.prod(grid):raise ValueError('Native/grade row count mismatch')
    for key in ('f_dc_0','f_dc_1','f_dc_2','opacity'):
        if not np.allclose(nv[key],v[key],rtol=1e-5,atol=1e-6):raise ValueError('Protected native appearance changed')
    xyz=columns(nv,('x','y','z')).reshape(*grid,3);gxyz=columns(v,('x','y','z')).reshape(*grid,3)
    prior=np.load(prior_path,allow_pickle=False)
    if prior.shape!=(h,w):raise ValueError('Prior/camera grid mismatch')
    report,maps=diagnose(xyz,gxyz,prior,f)
    if any(digest(p)!=hashes[k] for k,p in inputs.items()):raise ValueError('Source changed during audit')
    out.mkdir(parents=True,exist_ok=False)
    report.update(input_sha256=hashes,job=str(job),frame=frame,output_status='failed',previews={},scale_only_candidate=None)
    try:
        np.savez_compressed(out/'maps.npz',**maps)
        report['maps_sha256']=digest(out/'maps.npz')
        for name,data in maps.items():
            limits=(0.,2.,1.) if name.startswith('native_grid_relief') else (-.3,.3,0.)
            path=out/(name+'.png');_preview(data,*limits).save(path)
            report['previews'][name]=dict(file=path.name,sha256=digest(path),range=[limits[0],limits[1]],neutral=limits[2],colors='blue=low, white=neutral, red=high; NaN transparent')
        if export_scale_only:
            scale=report['tile_scale']['pooled_scale']
            if not .1<=scale<=10.:
                report['scale_only_candidate']=dict(status='rejected',reason='outside_experimental_scale_guard',scale=scale)
            else:
                path=out/'scale_only'/(frame+'.ply');path.parent.mkdir()
                write_similarity(native_path,path,f,w,h,scale)
                if any(digest(p)!=hashes[k] for k,p in inputs.items()):
                    path.unlink();raise ValueError('Source changed during similarity export')
                report['scale_only_candidate']=dict(status='comparison_only',scale=scale,path=path.relative_to(out).as_posix(),sha256=digest(path),metric_validated=False)
        report['output_status']='complete'
    finally:atomic_manifest(out/'report.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--frame',default='000000');p.add_argument('--output',type=Path,required=True);p.add_argument('--export-scale-only',action='store_true');a=p.parse_args()
    report=run(a.job,a.frame,a.output,export_scale_only=a.export_scale_only)
    print('SHARP2_SPATIAL_AUDIT='+str(a.output.resolve()/'report.json'),flush=True)
    print(json.dumps(dict(tile_scale=report['tile_scale']['equal_tile_scale'],relief=report['relief'],status=report['status']),allow_nan=False),flush=True)

if __name__=='__main__':main()

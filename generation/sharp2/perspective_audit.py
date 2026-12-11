"""7F: paired virtual-view raster audit of a sealed 7D/7E candidate.

Virtual views are not independent observations. Coverage losses are suspects,
not certified cracks; low source contribution is not proof of occlusion.
Read-only inputs, diagnostic only, never promote or repair a candidate.
"""
import argparse
import json
import math
from pathlib import Path
import time

import numpy as np
import torch
from PIL import Image
from scipy.ndimage import binary_erosion, label
from camera_contract import intrinsics, resize_crop
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from native_visibility import MIN_MASS
from native_spatial import _stats

MAX_PIXELS=250_000
# Keep the old names for the fast preset / existing audit consumers.
VIEWS=(('source',0,0),('yaw_left',-15,0),('yaw_right',15,0),('pitch_up',0,-15),('pitch_down',0,15))
PRESETS={'fast':15.,'enhanced':30.,'vr':45.}
MAX_EXTRA_VIEWS=8
MAX_RASTER_PIXELS=8_000_000
NATIVE_PILOT_PIXELS=1_100_000
RAYS=(('yaw_left',-1,0),('yaw_right',1,0),('pitch_up',0,-1),('pitch_down',0,1))


def _angle_tag(a):
    return f'{a:.6f}'.rstrip('0').rstrip('.').replace('.','p')


def view_plan(preset='vr',max_angle=None,extra_views=None,max_pixels=MAX_PIXELS):
    if preset not in (*PRESETS,'custom'):raise ValueError('unknown perspective preset')
    if preset=='custom':
        if max_angle is None:raise ValueError('custom requires max_angle')
        limit=float(max_angle)
    else:
        if max_angle is not None:raise ValueError('max_angle requires custom preset')
        limit=PRESETS[preset]
    if not math.isfinite(limit) or not 1<=limit<=45:raise ValueError('angle must be in [1,45] degrees')
    extra=(MAX_EXTRA_VIEWS if preset=='vr' else 0) if extra_views is None else extra_views
    if type(extra) is not int or not 0<=extra<=MAX_EXTRA_VIEWS:raise ValueError('invalid extra view budget')
    if type(max_pixels) is not int or not 1<=max_pixels<=MAX_RASTER_PIXELS:raise ValueError('invalid raster pixel budget')
    angles=sorted({*range(15,int(math.ceil(limit)),15),limit})
    views=[('source',0.,0.)]
    for a in angles:
        for name,y,p in RAYS:views.append((name if a==15 else name+'_'+_angle_tag(a),y*a,p*a))
    if preset=='vr' or (preset=='custom' and limit>=30):
        a=limit*2/3
        for y in (-1,1):
            for p in (-1,1):views.append((f'diag_{"left" if y<0 else "right"}_{"up" if p<0 else "down"}_{_angle_tag(a)}',y*a,p*a))
    return dict(preset=preset,max_angle_degrees=limit,max_extra_views=extra,max_pixels=max_pixels,axis_angles=angles,views=views)


def orbit_angle(yaw,pitch):
    # Angle between the original and rotated camera-center radial vectors
    # for the axis-centered pivot used by this audit (not Euler norm).
    return math.degrees(math.acos(max(-1.,min(1.,math.cos(math.radians(yaw))*math.cos(math.radians(pitch))))))


def refinement_plan(plan,results):
    """One bounded bisection round, along axial rays only; not a crack certificate."""
    choices=[]
    for name,y,p in RAYS:
        previous=(0.,results['source'])
        for a in plan['axis_angles']:
            key=name if a==15 else name+'_'+_angle_tag(a)
            b=results[key];lo,A=previous;previous=(a,b)
            # Missing reference support cannot establish a transition.
            if not A['reference_interior_pixels'] or not b['reference_interior_pixels']:continue
            def alert(r):return r['largest_interior_loss_component']>=r.get('component_alert_pixels',4) or r['interior_loss_fraction']>=.001
            x,z=alert(A),alert(b)
            if not (x or z) or a-lo<2.:continue
            mid=(a+lo)/2
            priority=(int(x!=z),max(A['interior_loss_fraction'],b['interior_loss_fraction']),-lo)
            choices.append((priority,(name+'_refine_'+_angle_tag(mid),y*mid,p*mid),dict(ray=name,interval_degrees=[lo,a],reason='alert_transition' if x!=z else 'interior_loss_alert')))
    choices.sort(key=lambda t:(-t[0][0],-t[0][1],-t[0][2],t[1][0]))
    return [(v,why) for _,v,why in choices[:plan['max_extra_views']]]

ALPHA_HIGH=.9
ALPHA_LOW=.5
OBSERVED_SHARE=.9
LOG_SPREAD=.05
LOG_NEIGHBOR=.05


def camera(pivot,yaw,pitch):
    """Rigid world-to-camera orbit about a fixed point in source camera space."""
    y,x=math.radians(yaw),math.radians(pitch)
    cy,sy,cx,sx=math.cos(y),math.sin(y),math.cos(x),math.sin(x)
    ry=pivot.new_tensor([[cy,0,sy],[0,1,0],[-sy,0,cy]])
    rx=pivot.new_tensor([[1,0,0],[0,cx,-sx],[0,sx,cx]])
    R=rx@ry; V=torch.eye(4,dtype=pivot.dtype,device=pivot.device)
    V[:3,:3]=R;V[:3,3]=pivot-R@pivot
    return V


def raster_grid(f,hw,max_pixels=MAX_PIXELS):
    h,w=hw; factor=math.sqrt(max_pixels/(h*w))
    # Explicit high-detail budgets supersample the R0 raster, not the source
    # depth observations. Legacy budgets remain downsample-only.
    if max_pixels<=NATIVE_PILOT_PIXELS:factor=min(1.,factor)
    hh,ww=max(1,int(h*factor)),max(1,int(w*factor))
    if hh*ww>max_pixels:
        if hh>=ww:hh=max(1,max_pixels//ww)
        else:ww=max(1,max_pixels//hh)
    K=resize_crop(intrinsics(f,hw),ww/w,hh/h)
    K[:2,2]+=.5 # gsplat samples half-integer pixel centers
    return (hh,ww),K


@torch.no_grad()
def render(g,observed,V,K,hw,backend):
    p,q,s,o,c=(g.mean_vectors[0],g.quaternions[0],g.singular_values[0],g.opacities[0].reshape(-1),g.colors[0])
    h,w=hw; z=p@V[2,:3]+V[2,3];front=z>1e-6
    if not bool(front.any()):raise ValueError('no rows in front of audit camera')
    origin=z[front].log().median(); l=torch.where(front,z.clamp_min(1e-6).log()-origin,0.)
    features=torch.stack((l,l.square(),observed.to(p.dtype)),1)
    def raster(values):
        rgb,alpha,_=backend(p,q,s,o,values.contiguous(),V[None],K[None],w,h,
            render_mode='RGB',near_plane=1e-6,packed=True,rasterize_mode='classic')
        if rgb.shape!=(1,h,w,3) or alpha.shape!=(1,h,w,1):raise ValueError('invalid perspective raster shape')
        a=alpha[0,...,0];v=rgb[0]
        if not bool(torch.isfinite(v).all()&torch.isfinite(a).all()&(a>=0).all()&(a<=1.00001).all()):raise ValueError('invalid perspective raster values')
        return v,a.clamp(0,1)
    v,a=raster(features);rgb,a2=raster(c)
    if not torch.allclose(a,a2,atol=2e-4,rtol=2e-3):raise ValueError('feature and appearance alpha mismatch')
    m,m2,share=(v/a.clamp_min(1e-6)[...,None]).unbind(-1)
    var=m2-m.square();covered=a>1e-6;tol=2e-5*(1+m2.abs()+m.square())
    if bool((covered&((var < -tol)|(share < -1e-4)|(share>1.0001))).any()):raise ValueError('invalid perspective moments')
    z=(m+origin).exp();std=var.clamp_min(0).sqrt()
    if not bool((~covered|(torch.isfinite(z)&(z>0))).all()):raise ValueError('invalid perspective depth')
    return dict(alpha=a,depth=torch.where(covered,z,float('nan')),log_std=torch.where(covered,std,float('nan')),
                source_observed_share=torch.where(covered,share.clamp(0,1),float('nan')),rgb=rgb,
                coherent=covered&(std<=LOG_SPREAD)&(tol<=LOG_SPREAD**2/4))


@torch.no_grad()
def probe_camera_contract(backend,device):
    """Check actual non-identity viewmat, feature blending and depth convention."""
    from multisource_job import G
    p=torch.tensor([[[0.,0.,2.],[0.,0.,4.]]],device=device)
    q=torch.tensor([[[1.,0.,0.,0.]]*2],device=device)
    s=torch.full_like(p,.1);o=torch.tensor([[.99,.9]],device=device)
    g=G(p,s,q,torch.full_like(p,.25),o)
    seen=torch.tensor([True,False],device=device)
    K=torch.as_tensor(raster_grid(30.,(15,15))[1],device=device,dtype=p.dtype)
    # The pivot Gaussian stays at center. The rear Gaussian is displaced
    # outside its 3-sigma footprint at that pixel by the translated camera.
    expected=dict(alpha=.99,depth=2.,source_observed_share=1.,linear_rgb=.99*.25)
    measured={}
    for yaw,pitch in ((15,0),(-45,0),(45,0),(0,-45),(0,45),(30,30)):
        r=render(g,seen,camera(p[0,0],yaw,pitch),K,(15,15),backend)
        values={k:float(r[k][7,7]) for k in ('alpha','depth','source_observed_share')}
        values['linear_rgb']=float(r['rgb'][7,7,0])
        if any(not math.isclose(values[k],v,rel_tol=0.,abs_tol=.004 if k=='depth' else .003) for k,v in expected.items()):
            raise RuntimeError(f'Native orbit raster contract failed at {yaw},{pitch}: {values} vs {expected}')
        measured[f'{yaw},{pitch}']=values
    return dict(status='passed',expected=expected,measured=measured['15,0'],by_angle=measured)


def compare(before,after,*,sample_stride=1):
    """Freeze reference support; do not score disoccluded/ambiguous areas as holes."""
    def cpu(x):return x.detach().cpu().numpy()
    a,b=before['alpha'],after['alpha'];z=before['depth']
    strong=(a>=ALPHA_HIGH)&before['coherent']&(before['source_observed_share']>=OBSERVED_SHARE)
    # Exclude frame, silhouettes, mixed layers and depth discontinuities from
    # the interior loss proxy. This is intentionally conservative on steep surfaces.
    l=cpu(z.log());safe=cpu(strong); interior=binary_erosion(safe,structure=np.ones((2*sample_stride+1,2*sample_stride+1),bool),border_value=0)
    for dy,dx in ((-sample_stride,0),(sample_stride,0),(0,-sample_stride),(0,sample_stride)):
        interior &= np.abs(l-np.roll(l,(dy,dx),(0,1)))<=LOG_NEIGHBOR
    interior=torch.as_tensor(interior,device=a.device)
    loss=(a>=ALPHA_HIGH)&(b<ALPHA_LOW);gain=(a<ALPHA_LOW)&(b>=ALPHA_HIGH)
    suspect=interior&loss
    unknown_after=(b>=ALPHA_HIGH)&(after['source_observed_share']<OBSERVED_SHARE)
    unknown_before=(a>=ALPHA_HIGH)&(before['source_observed_share']<OBSERVED_SHARE)
    common=interior&(b>=ALPHA_HIGH)&after['coherent']&(after['source_observed_share']>=OBSERVED_SHARE)
    new_unknown=unknown_after&~unknown_before
    persistent_unknown=unknown_before&unknown_after
    log_change=torch.where(common,(before['depth'].log()-after['depth'].log()).abs(),float('nan'))
    comp,n=label(cpu(suspect)); sizes=np.bincount(comp.ravel())[1:]
    def count(x):return int(x.sum())
    def stats(x):return _stats(x)
    # RGB is premultiplied linear appearance with black background; differences
    # include alpha, changed ordering and parallax. No target photo in these views.
    delta=(before['rgb']-after['rgb']).abs().mean(-1)
    report=dict(reference_interior_pixels=count(interior),common_interior_pixels=count(common),
        lost_high_alpha_pixels=count(loss),gained_high_alpha_pixels=count(gain),interior_loss_suspect_pixels=count(suspect),
        interior_loss_fraction=count(suspect)/count(interior) if bool(interior.any()) else None,largest_interior_loss_component=int(sizes.max()) if n else 0,
        interior_loss_components=int(n),reference_low_source_mass_pixels=count(unknown_before),
        candidate_low_source_mass_pixels=count(unknown_after),new_low_source_mass_pixels=count(new_unknown),persistent_low_source_mass_pixels=count(persistent_unknown),
        other_coverage_loss_pixels=count(loss&~interior),
        interior_log_depth_change=stats(log_change[common]),
        interior_linear_rgb_change=stats(delta[common]),alpha_change=stats((b-a).abs().flatten()),
        status='diagnostic_only' if bool(interior.any()) else 'insufficient_reference_interior')
    maps=dict(reference_alpha=a,candidate_alpha=b,reference_depth=before['depth'],candidate_depth=after['depth'],
        reference_log_std=before['log_std'],candidate_log_std=after['log_std'],
        reference_source_observed_share=before['source_observed_share'],candidate_source_observed_share=after['source_observed_share'],
        reference_interior=interior,coverage_loss=loss,coverage_gain=gain,interior_loss_suspect=suspect,
        low_source_mass_reference=unknown_before,low_source_mass_candidate=unknown_after,new_low_source_mass=new_unknown,
        persistent_low_source_mass=persistent_unknown,common_interior=common,interior_log_depth_change=log_change,linear_rgb_change=delta)
    return report,maps


def _rgb(x):
    from enhanced_ply import to_srgb
    return Image.fromarray(np.round(to_srgb(x.detach().cpu().numpy().clip(0,1))*255).astype('uint8'),'RGB')


@torch.no_grad()
def framing(g,observed,V,K,hw,rendered):
    """Center-only framing diagnostic; not the clipped footprint of a Gaussian."""
    h,w=hw;p=g.mean_vectors[0];q=p[observed]@V[:3,:3].T+V[:3,3]
    front=q[:,2]>1e-6;uv=q@K.T;xy=uv[:,:2]/q[:,2:].clamp_min(1e-6)
    inside=front&(xy[:,0]>=0)&(xy[:,0]<w)&(xy[:,1]>=0)&(xy[:,1]<h)
    a=rendered['alpha'];border=torch.zeros_like(a,dtype=torch.bool);border[[0,-1],:]=True;border[:,[0,-1]]=True
    return dict(observed_center_count=len(q),front_center_fraction=float(front.float().mean()),
        in_frame_center_fraction=float(inside.float().mean()),high_alpha_border_fraction=float((a[border]>=ALPHA_HIGH).float().mean()),
        role='source-observed center framing proxy, not silhouette clipping or visibility truth')


def audit(baseline,candidate,observed,f,hw,backend,out,*,preset='vr',max_angle=None,extra_views=None,max_pixels=MAX_PIXELS,attribute_rows=False,detail_pixels=0):
    if type(detail_pixels) is not int or not 0<=detail_pixels<=MAX_RASTER_PIXELS:raise ValueError('invalid detail pixel budget')
    from perspective_detail import regions,crop_grid,attribute
    p=baseline.mean_vectors[0]
    if observed.shape!=(len(p),) or observed.dtype!=torch.bool or observed.device!=p.device or not bool(observed.any()):raise ValueError('no valid source mass evidence')
    if candidate.mean_vectors.shape!=baseline.mean_vectors.shape:raise ValueError('row count changed')
    for k in ('colors','opacities'):
        if not torch.equal(getattr(baseline,k),getattr(candidate,k)):raise ValueError('appearance changed')
    # Axis-centered pivot matches 7E convention; same camera for both states.
    pivot=p.new_tensor([0.,0.,0.]);pivot[2]=p[observed,2].median()
    plan=view_plan(preset,max_angle,extra_views,max_pixels)
    shape,k=raster_grid(f,hw,max_pixels);K=torch.as_tensor(k,device=p.device,dtype=p.dtype)
    sample_scale=max(1.,min(shape[0]/hw[0],shape[1]/hw[1])); sample_stride=max(1,round(sample_scale))
    if p.is_cuda and max_pixels>NATIVE_PILOT_PIXELS:
        free,total=torch.cuda.mem_get_info(p.device)
        # Conservative preflight for raster maps and temporary buffers; gsplat
        # tile intersection memory remains scene dependent. Never claim an OOM guarantee.
        required=shape[0]*shape[1]*256+len(p)*128+1024**3
        if free<required:raise RuntimeError(f'insufficient free VRAM for requested perspective raster: {free} < {required} bytes')
    result=dict(pivot=pivot.tolist(),raster_hw=list(shape),intrinsics_half_pixel=K.tolist(),views={},
        sampling_scale=sample_scale,interior_sample_stride=sample_stride,
        supersampled_raster=sample_scale>1.,observation_resolution_increased=False,detail_full_grid_budget=detail_pixels,row_attribution_requested=attribute_rows,
        sampling=plan,adaptive_views=[],camera_policy='fixed shared intrinsics and axis-centered median source depth; no autozoom',
        angle_policy='same diagnostic thresholds at all angles; wider views have no independent geometry evidence')
    def evaluate(name,yaw,pitch):
        start=time.perf_counter()
        V=camera(pivot,yaw,pitch);a=render(baseline,observed,V,K,shape,backend);b=render(candidate,observed,V,K,shape,backend)
        summary,maps=compare(a,b,sample_stride=sample_stride); folder=out/name;folder.mkdir()
        _rgb(a['rgb']).save(folder/'scale_only.png');_rgb(b['rgb']).save(folder/'transport.png')
        # Red = interior loss suspect; amber = other coverage loss; cyan = low source mass;
        # blue = persistent low-source-mass; cyan = newly prominent low-source-mass;
        # green = coverage gain. Suspects take precedence. No automatic filling.
        canvas=np.zeros((*shape,3),np.uint8)
        for key,color in [('persistent_low_source_mass',(55,95,170)),('new_low_source_mass',(0,185,225)),('coverage_gain',(40,175,95)),('coverage_loss',(240,165,40)),('interior_loss_suspect',(230,35,45))]:
            canvas[maps[key].cpu().numpy()]=color
        Image.fromarray(canvas,'RGB').save(folder/'classification.png')
        np.savez_compressed(folder/'maps.npz',**{k:v.cpu().numpy() for k,v in maps.items()})
        if attribute_rows:
            evidence,rows=attribute(baseline,candidate,V,K,shape,maps['interior_loss_suspect'],backend)
            if rows is not None:np.savez_compressed(folder/'row_loss.npz',**rows)
            summary['row_attribution']=evidence
        if detail_pixels>max_pixels:
            # At most two largest pilot components per view, at a higher
            # sampling density. Crop without changing the physical camera.
            detail_shape,detail_k=raster_grid(f,hw,detail_pixels)
            detail=[]
            for i,region in enumerate(regions(maps['interior_loss_suspect'].cpu().numpy())):
                box=crop_grid(shape,detail_shape,region['box'])
                if box is None:
                    detail.append(dict(region=region,status='skipped_crop_budget'));continue
                y,x,Y,X=box;dk=torch.as_tensor(detail_k.copy(),device=p.device,dtype=p.dtype);dk[0,2]-=x;dk[1,2]-=y
                size=(Y-y,X-x);dr=render(baseline,observed,V,dk,size,backend);dc=render(candidate,observed,V,dk,size,backend)
                ds,dm=compare(dr,dc,sample_stride=max(1,round(min(detail_shape[0]/hw[0],detail_shape[1]/hw[1]))))
                dst=folder/f'detail_{i}';dst.mkdir();_rgb(dr['rgb']).save(dst/'scale_only.png');_rgb(dc['rgb']).save(dst/'transport.png')
                np.savez_compressed(dst/'maps.npz',**{k:v.cpu().numpy() for k,v in dm.items()})
                if attribute_rows:
                    ds['row_attribution'],rows=attribute(baseline,candidate,V,dk,size,dm['interior_loss_suspect'],backend)
                    if rows is not None:np.savez_compressed(dst/'row_loss.npz',**rows)
                detail.append(dict(region=region,box=list(box),raster_hw=list(size),intrinsics_half_pixel=dk.tolist(),summary=ds,
                    artifacts={file.name:digest(file) for file in dst.iterdir()}))
                del dr,dc,dm
            summary['detail_crops']=detail
        summary.update(component_alert_pixels=math.ceil(4*sample_scale**2),yaw_degrees=yaw,pitch_degrees=pitch,orbit_degrees=orbit_angle(yaw,pitch),world_to_camera=V.tolist(),
            camera_center=(-V[:3,:3].T@V[:3,3]).tolist(),reference_framing=framing(baseline,observed,V,K,shape,a),
            candidate_framing=framing(candidate,observed,V,K,shape,b),artifacts={x.name:digest(x) for x in folder.iterdir() if x.is_file()})
        summary['elapsed_seconds']=time.perf_counter()-start
        result['views'][name]=summary
        del a,b,maps
    for view in plan['views']:evaluate(*view)
    for view,reason in refinement_plan(plan,result['views']):
        evaluate(*view);result['adaptive_views'].append(dict(view=view[0],**reason))
    result['executed_views']=len(result['views'])
    result['maximum_executed_orbit_degrees']=max(v['orbit_degrees'] for v in result['views'].values())
    result['refinement_policy']=dict(rounds=1,minimum_interval_degrees=2.,component_alert_pixels=math.ceil(4*sample_scale**2),fraction_alert=.001,role='sampling priority only, not an acceptance threshold')
    return result


def run(transport_dir,output,*,device='cuda',backend=None,preset='vr',max_angle=None,extra_views=None,max_pixels=MAX_PIXELS):
    from native_reference import verify
    from enhanced_ply import inspect,to_linear
    from ply_audit import columns
    from multisource_job import G
    from raster_backend import RasterBackend
    plan=view_plan(preset,max_angle,extra_views,max_pixels)
    root=Path(transport_dir).resolve(strict=True);out=Path(output).resolve()
    transport_report=root/'report.json';report_sha=digest(transport_report);r=json.loads(transport_report.read_text(encoding='utf-8'))
    if digest(transport_report)!=report_sha:raise ValueError('transport report changed during read')
    job=Path(r['job']).resolve(strict=True)
    if any(out==x or out.is_relative_to(x) for x in (job,root)):raise ValueError('audit output must be outside input directories')
    if r['schema']!='sharp2.native_spatial/2' or r['status']!='diagnostic_complete':raise ValueError('invalid transport report')
    d=r['native_transport'];frame=r['frame']
    out.mkdir(parents=True,exist_ok=False)
    result=dict(schema='sharp2.perspective_audit/1',status='failed',transport_report_sha256=report_sha,
        source_job=str(job),transport_dir=str(root),sampling=plan,independent_view_validated=False,metric_validated=False,geometry_published=False,
        role='paired virtual-view comparison; coverage loss is not proof of a crack; low source mass is not proof of occlusion',
        thresholds=dict(alpha_high=ALPHA_HIGH,alpha_low=ALPHA_LOW,source_observed_share=OBSERVED_SHARE,log_spread=LOG_SPREAD,log_neighbor=LOG_NEIGHBOR,source_min_mass=MIN_MASS))
    start=time.perf_counter()
    try:
        if d['status']=='regional_diagnostic_candidate' and not r['geometry_published']:
            result.update(status='skipped_no_ply',reason='regional experiment is in memory; use its inline perspective report');return result
        if d['status']!='accepted_single_view_candidate' or not r['geometry_published']:
            if d['status']!='rollback' or r['geometry_published']:raise ValueError('inconsistent transport publication')
            result.update(status='skipped_no_candidate',reason=d['reason']);return result
        nr=verify(job,frame);h,w=nr['image_hw'];f=nr['focal_px'];n=math.prod(nr['grid_lhw'])
        native=job/'native_reference'/f'{frame}.ply';candidate=root/'native_transport'/f'{frame}.ply';rows=root/'row_visibility.npz'
        if d['path']!=candidate.relative_to(root).as_posix():raise ValueError('unexpected candidate path')
        manifest=job/'native_reference'/f'{frame}.json'
        inputs={native:nr['ply_sha256'],candidate:d['sha256'],rows:d['row_visibility_sha256'],transport_report:report_sha,
                manifest:digest(manifest),job/'cache'/f'{frame}.png':nr['source_sha256']['image'],
                job/'cache'/f'{frame}.npz':nr['source_sha256']['depth_cache']}
        if r['input_sha256']['native']!=nr['ply_sha256'] or any(digest(k)!=v for k,v in inputs.items()):raise ValueError('perspective input integrity mismatch')
        scale=float(d['scale'])
        if not math.isfinite(scale) or scale<=0:raise ValueError('invalid similarity scale')
        if backend is None and (device!='cuda' or not torch.cuda.is_available()):raise RuntimeError('native perspective audit requires CUDA')
        if device=='cuda':torch.cuda.reset_peak_memory_stats()
        nv,_=inspect(native,f,w,h,mmap=False);cv,_=inspect(candidate,f,w,h,mmap=False)
        if len(nv)!=n or len(cv)!=n:raise ValueError('row count mismatch')
        for key in ('f_dc_0','f_dc_1','f_dc_2','opacity'):
            if not np.array_equal(nv[key],cv[key]):raise ValueError('appearance bytes changed')
        with np.load(rows,allow_pickle=False) as archive:mass=np.array(archive['total_mass'],copy=True)
        if mass.shape!=(n,) or not np.isfinite(mass).all() or np.any(mass<0):raise ValueError('invalid source mass')
        def ten(x):return torch.as_tensor(np.array(x,copy=True),device=device,dtype=torch.float32)
        def load(v):
            c=.5+.28209479177387814*columns(v,('f_dc_0','f_dc_1','f_dc_2'))
            if np.any((c<-1e-6)|(c>1+1e-6)):raise ValueError('invalid PLY color')
            g=G(ten(columns(v,('x','y','z')))[None],ten(columns(v,('scale_0','scale_1','scale_2'))).exp()[None],
                ten(columns(v,('rot_0','rot_1','rot_2','rot_3')))[None],ten(to_linear(c.clip(0,1)))[None],ten(v['opacity']).sigmoid()[None])
            if not all(bool(torch.isfinite(x).all()) for x in g) or not bool((g.mean_vectors[...,2]>0).all()&(g.singular_values>0).all()&((g.quaternions.norm(dim=-1)-1).abs()<1e-4).all()):raise ValueError('invalid audit PLY geometry')
            return g
        a=load(nv);b=load(cv);del nv,cv
        a=a._replace(mean_vectors=a.mean_vectors*scale,singular_values=a.singular_values*scale)
        raster=backend if backend is not None else RasterBackend()
        result['orbit_probe']=probe_camera_contract(raster,device)
        result.update(audit(a,b,ten(mass)>=MIN_MASS,f,(h,w),raster,out,preset=preset,max_angle=max_angle,extra_views=extra_views,max_pixels=max_pixels),backend=raster.version,scale=scale,
                      backend_is_native=backend is None,
                      source_rows=n,observed_rows=int((mass>=MIN_MASS).sum()),input_sha256={str(k):v for k,v in inputs.items()})
        if any(digest(k)!=v for k,v in inputs.items()):raise ValueError('perspective inputs changed during audit')
        result['status']='diagnostic_complete';return result
    except BaseException as exc:
        result['error']=str(exc);raise
    finally:
        result['elapsed_seconds']=time.perf_counter()-start
        if device=='cuda' and torch.cuda.is_available():result.update(peak_allocated_gib=torch.cuda.max_memory_allocated()/2**30,peak_reserved_gib=torch.cuda.max_memory_reserved()/2**30)
        atomic_manifest(out/'report.json',result)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('transport_dir',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--preset',choices=(*PRESETS,'custom'),default='vr');p.add_argument('--max-angle',type=float);p.add_argument('--extra-views',type=int);p.add_argument('--max-pixels',type=int,default=MAX_PIXELS);a=p.parse_args()
    r=run(a.transport_dir,a.output,preset=a.preset,max_angle=a.max_angle,extra_views=a.extra_views,max_pixels=a.max_pixels);print('SHARP2_PERSPECTIVE_AUDIT='+str(a.output.resolve()/'report.json'));print(r['status'])

if __name__=='__main__':main()

"""One-level, budgeted, visible-surface refinement of the direct RGB reference.
Replace a coarse sample by four independently sampled children. No duplication,
RGB-to-depth inference, SHARP modification or claim of moment conservation.
"""
import numpy as np
from direct_anatomy import build,valid_depth
from camera_contract import intrinsics,projection_jacobian
from scipy.spatial.transform import Rotation


def refine(base,z,alpha,rgb,K,*,stride,max_points=2_000_000,support=None,normals=None,
           color_threshold=.12,geometry_threshold=.08,jump=.035,subject_guard=None):
    if type(stride)!=int or stride not in (2,4,8,16) or type(max_points)!=int or max_points<1 or not 0<color_threshold<=1 or not 0<geometry_threshold<=1 or not 0<jump<=.1:
        raise ValueError('invalid adaptive refinement policy')
    z=np.asarray(z); alpha=np.asarray(alpha); rgb=np.asarray(rgb); K=intrinsics(K)
    valid=valid_depth(z,alpha)
    if rgb.shape!=(*z.shape,3) or rgb.dtype!=np.uint8:raise ValueError('aligned uint8 RGB required')
    if support is not None:
        support=np.asarray(support)
        if support.shape!=z.shape or support.dtype!=bool:raise ValueError('invalid support')
        valid &= support
    uv=base['uv']; n=len(uv); h,w=z.shape
    if not n or n>max_points or uv.shape!=(n,2) or not np.issubdtype(uv.dtype,np.integer) or (uv<0).any() or (uv[:,0]>=w).any() or (uv[:,1]>=h).any() or (uv%stride).any() or len(np.unique(uv,axis=0))!=n:
        raise ValueError('invalid coarse samples or budget')
    x,y=uv.T
    if not valid[y,x].all():raise ValueError('coarse sample outside support')
    # Native samples must be on the actual depth field; never use a transformed SHARP state here.
    projected=base['means']@K.T
    if not np.allclose(projected[:,:2]/projected[:,2:],uv,atol=.002,rtol=0) or not np.allclose(base['means'][:,2],z[y,x],rtol=2e-6,atol=0) or not np.array_equal(base['rgb'],rgb[y,x]):
        raise ValueError('coarse reference does not match depth/RGB')
    step=stride//2; offsets=np.array([[0,0],[step,0],[0,step],[step,step]],dtype=np.int32)
    safe=(x+stride<=w)&(y+stride<=h)&(alpha[y,x]>=.95)
    if subject_guard is not None:
        if subject_guard.core.shape!=z.shape:raise ValueError("subject guard grid mismatch")
        safe &= subject_guard.safe(base,K)
    color=np.zeros(n);geom=np.zeros(n); inv=np.linalg.inv(K)
    # Bounded batches; every pixel of a candidate cell must be supported.
    for i in range(0,n,32768):
        sl=slice(i,min(n,i+32768));xx=x[sl];yy=y[sl]; zz=z[yy,xx]; p=base['means'][sl];normal=base['normal'][sl];c=rgb[yy,xx].astype(np.float32)/255
        ok=safe[sl].copy();cc=np.zeros(len(xx));gg=np.zeros(len(xx))
        # A conservative full-cell depth-range guard protects silhouettes and discontinuities.
        for dy in range(stride):
            for dx in range(stride):
                xi=np.minimum(xx+dx,w-1);yi=np.minimum(yy+dy,h-1);d=z[yi,xi]
                good=valid[yi,xi]&(alpha[yi,xi]>=.95)&(np.abs(d-zz)<=jump*zz)
                if subject_guard is not None:good &= subject_guard.core[yi,xi]
                ok &= good
                # Only actual fine samples can justify the proposed four-child refinement.
                if dx in (0,step) and dy in (0,step):
                    q=(np.stack((xi,yi,np.ones(len(xi))),axis=1)@inv.T)*np.where(good,d,zz)[:,None]
                    r=np.abs(np.sum((q-p)*normal,axis=1))/(zz*stride/min(K[0,0],K[1,1]))
                    gg=np.maximum(gg,r)
                    cc=np.maximum(cc,np.max(np.abs(rgb[yi,xi].astype(np.float32)/255-c),axis=1))
        safe[sl]=ok;color[sl]=cc;geom[sl]=gg
    score=np.maximum(color/color_threshold,geom/geometry_threshold)
    eligible=np.flatnonzero(safe&(score>=1))
    order=eligible[np.argsort(-score[eligible],kind='stable')]
    chosen=order[:(max_points-n)//3]
    report=dict(coarse_count=n,eligible_parents=len(eligible),protected_cells=int((~safe).sum()),budget_selected=len(chosen),color_trigger_parents=int((safe&(color>=color_threshold)).sum()),geometry_trigger_parents=int((safe&(geom>=geometry_threshold)).sum()),replaced_parents=0,child_count=0,final_count=n,stride=stride,child_stride=step,metric_validated=False,geometry_published=False)
    provenance=dict(parent_uv=uv.copy(),level=np.zeros(n,dtype=np.uint8))
    if not len(chosen):return {k:v.copy() for k,v in base.items()},provenance,report
    coords=(uv[chosen,None,:]+offsets).reshape(-1,2)
    child_support=np.zeros(z.shape,bool);child_support[coords[:,1],coords[:,0]]=True
    try:
        fine,_=build(z,alpha,rgb,K,normals=normals,support=child_support,stride=step,max_points=max_points,jump=jump)
    except ValueError as exc:
        if str(exc)!='no supported tangent samples':raise
        report['rejected_incomplete_parents']=len(chosen)
        return {k:v.copy() for k,v in base.items()},provenance,report
    # All four siblings must survive the tangent/grazing gate. No partial parent deletion.
    keys=fine['uv'][:,1].astype(np.int64)*w+fine['uv'][:,0]; ix=np.argsort(keys); keys=keys[ix]
    requested=coords[:,1].astype(np.int64)*w+coords[:,0]; pos=np.searchsorted(keys,requested); present=pos<len(keys); pos=np.minimum(pos,len(keys)-1);present &= keys[pos]==requested
    complete=present.reshape(-1,4).all(1); chosen=chosen[complete]; fi=ix[pos.reshape(-1,4)[complete]]
    report['rejected_incomplete_parents']=int((~complete).sum())
    # Audit shrinkage in the native camera plane (before the renderer's EWA floor).
    # Both tangent directions must shrink even on an oblique, clipped footprint.
    def projected_cov(data,rows):
        Q=Rotation.from_quat(data['quats'][rows][:,[1,2,3,0]]).as_matrix()
        A=projection_jacobian(data['means'][rows],K)@(Q[:,:,:2]*data['scales'][rows,None,:2])
        return A@A.transpose(0,2,1)
    smaller=np.ones(len(chosen),bool)
    for i in range(0,len(chosen),16384):
        sl=slice(i,min(i+16384,len(chosen))); ids=chosen[sl]; kids=fi[sl].ravel()
        B=projected_cov(base,ids); C=projected_cov(fine,kids)
        vals,U=np.linalg.eigh(B); W=(U/np.sqrt(vals)[:,None,:])@U.transpose(0,2,1); W=np.repeat(W,4,axis=0)
        ratio2=np.linalg.eigvalsh(W@C@W.transpose(0,2,1))[:,-1].reshape(-1,4)
        thick=fine['scales'][kids,2].reshape(-1,4)<=base['scales'][ids,2,None]*.85
        smaller[sl]=(ratio2<=.80**2).all(1)&thick.all(1)
    if subject_guard is not None:
        smaller &= subject_guard.safe({k:v[fi.ravel()] for k,v in fine.items()},K).reshape(-1,4).all(1)
    report['rejected_size_parents']=int((~smaller).sum()); chosen=chosen[smaller];fi=fi[smaller].ravel()
    if not len(chosen):return {k:v.copy() for k,v in base.items()},provenance,report
    keep=np.ones(n,bool);keep[chosen]=False
    out={k:np.concatenate((v[keep],fine[k][fi])) for k,v in base.items()}
    provenance=dict(parent_uv=np.concatenate((uv[keep],np.repeat(uv[chosen],4,axis=0))),level=np.concatenate((np.zeros(keep.sum(),np.uint8),np.ones(len(fi),np.uint8))))
    # Each child uses its own local tangent and native sample. World-axis ratio is a diagnostic only.
    report.update(replaced_parents=len(chosen),child_count=len(fi),final_count=len(out['uv']),rejected_incomplete_parents=int((~complete).sum()),nominal_tangent_sigma_ratio=step/stride,maximum_admitted_projected_tangent_sigma_ratio=.8,maximum_admitted_normal_thickness_ratio=.85,retained_parent_count=int(keep.sum()),median_world_tangent_scale_ratio=float(np.median(fine['scales'][fi,:2].max(1)/np.repeat(base['scales'][chosen,:2].max(1),4))))
    return out,provenance,report


def compare_renders(base_folder,candidate_folder,base_views,candidate_views,rgb,alpha,*,min_improvement=.01,max_loss=.02):
    """Diagnostic paired raster gate; source RGB and held baseline coverage, not novel-view truth."""
    from pathlib import Path
    from PIL import Image
    from enhanced_ply import to_linear
    a,b=Path(base_folder),Path(candidate_folder)
    if not 0<min_improvement<=1 or not 0<max_loss<=1:raise ValueError('invalid render gate policy')
    if base_views['grid_hw']!=candidate_views['grid_hw'] or not np.allclose(base_views['K_half_pixel'],candidate_views['K_half_pixel'],rtol=0,atol=1e-8) or abs(base_views['pivot_z']-candidate_views['pivot_z'])>1e-6 or base_views['backend']!=candidate_views['backend']:
        raise ValueError('paired render cameras/backends differ')
    h,w=base_views['grid_hw']; native=tuple(rgb.shape[:2])==(h,w)
    target=to_linear(np.array(Image.fromarray(rgb).resize((w,h),Image.Resampling.BOX)).astype(np.float32)/255)
    mask=np.array(Image.fromarray(np.rint(alpha*255).astype(np.uint8)).resize((w,h),Image.Resampling.BOX))>=250
    rows=[]; source=None
    def load(folder,name):return np.array(Image.open(folder/name)).astype(np.float32)/255
    if [v['yaw'] for v in base_views['views']]!=[v['yaw'] for v in candidate_views['views']]:raise ValueError('paired view lists differ')
    for v,u in zip(base_views['views'],candidate_views['views']):
        ba=load(a,v['alpha']);ca=load(b,u['alpha']);covered=ba>=.9;loss=int((covered&(ca<.8)).sum());den=int(covered.sum())
        if ba.shape!=(h,w) or ca.shape!=(h,w):raise ValueError('paired alpha raster mismatch')
        row=dict(yaw=v['yaw'],baseline_covered=den,lost_covered=loss,lost_fraction=loss/max(den,1),new_opaque_pixels=int(((ba<.2)&(ca>.8)).sum()),alpha_mass_relative_change=float((ca.sum(dtype=np.float64)-ba.sum(dtype=np.float64))/max(ba.sum(dtype=np.float64),1e-12)))
        rows.append(row)
        if v['yaw']==0 and mask.any():
            before=to_linear(load(a,v['rgb']));after=to_linear(load(b,u['rgb']))
            e0=float(np.mean((before[mask]-target[mask])**2));e1=float(np.mean((after[mask]-target[mask])**2));source=dict(mse_before=e0,mse_after=e1,relative_improvement=(e0-e1)/max(e0,1e-12),evaluated_pixels=int(mask.sum()))
    # A reduced-resolution render can hide losses or details; never qualify it as native detail evidence.
    passed=bool(native and source and source['relative_improvement']>=min_improvement and all(r['baseline_covered']>0 and r['lost_fraction']<=max_loss and r['new_opaque_pixels']/r['baseline_covered']<=max_loss and abs(r['alpha_mass_relative_change'])<=max_loss for r in rows))
    return dict(status='diagnostic_gate_passed' if passed else 'diagnostic_gate_not_passed',native_raster=native,source=source,views=rows,policy=dict(min_source_improvement=min_improvement,max_coverage_loss_fraction=max_loss,max_new_opaque_fraction=max_loss,max_absolute_alpha_mass_change=max_loss),independent_view_validated=False,geometry_published=False)


def opacity_retry_needed(gate):
    """Only attempt attenuation when native render improves, but is too opaque.
    No retry on insufficient native evidence or an existing loss of coverage.
    """
    p=gate['policy'];rows=gate['views'];s=gate['source']
    return bool(gate['status']!='diagnostic_gate_passed' and gate['native_raster'] and s and s['relative_improvement']>=p['min_source_improvement'] and rows and
                all(r['baseline_covered']>0 and r['lost_fraction']<=p['max_coverage_loss_fraction'] and r['alpha_mass_relative_change']>=-p['max_absolute_alpha_mass_change'] for r in rows) and
                any(r['alpha_mass_relative_change']>p['max_absolute_alpha_mass_change'] or r['new_opaque_pixels']/r['baseline_covered']>p['max_new_opaque_fraction'] for r in rows))


def attenuate_children(data,provenance,*,factor=.9):
    """Bounded opacity proposal, not analytic alpha conservation. Retest every view."""
    level=np.asarray(provenance['level']);o=data['opacities']
    if not .9<=factor<=1 or level.shape!=o.shape or not np.isin(level,[0,1]).all() or not np.isfinite(o).all() or not ((o>0)&(o<1)).all():raise ValueError('invalid opacity attenuation')
    candidate={k:v.copy() for k,v in data.items()}
    candidate['opacities'][level==1]*=factor
    return candidate

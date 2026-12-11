"""Experimental SAPIENS-first *visible* depth candidate. No Gaussian mutation.

Reuse the established graph/admission and perspective-normal contracts. DP2 may
add a bounded high-pass residual, not overwrite low-frequency human shape.
All scale is relative, and no depth predictor is independent ground truth.
"""
import math
import torch
from multiband_fusion import _sum_edges, _degree, screened_lowpass
from cross_source import depth_agreement, normal_stencil_comparison
from local_admission import depth_admission


@torch.no_grad()
def _normal_gate(base, proposed, alpha, normals, K, support, jump, *, batch=65536):
    h,w=base.shape; admitted=torch.zeros_like(support); compared=admitted.clone()
    improved=admitted.clone()
    for i in range(0,(h-2)*(w-2),batch):
        idx=torch.arange(i,min(i+batch,(h-2)*(w-2)),device=base.device)
        y,x=idx//(w-2)+1,idx%(w-2)+1
        _,b,db=normal_stencil_comparison(base,alpha,normals,K,y,x,jump,admitted=support)
        _,c,dc=normal_stencil_comparison(proposed,alpha,normals,K,y,x,jump,admitted=support)
        ok=b&c; ab=db.abs().acos(); ac=dc.abs().acos()
        compared[y,x]=ok
        admitted[y,x]=ok&(ac<=math.radians(30))&(ac<=ab+math.radians(.25))
        improved[y,x]=ok&(ac<ab-math.radians(.25))
    return admitted,compared,improved


@torch.no_grad()
def subject_scale(subject, base, K):
    """Robust projected support span, in normalized camera-plane units.

    Ignore the outer 2% of mass on each axis. This is not a head diameter,
    actual anatomical length or independently established metric scale.
    """
    def span(counts):
        c=counts.to(torch.float64).cumsum(0); total=c[-1]
        lo=int(torch.searchsorted(c,total*.02)); hi=int(torch.searchsorted(c,total*.98))
        return hi-lo+1
    width=span(subject.sum(0));height=span(subject.sum(1))
    fx,fy=float(K[0,0]),float(K[1,1])
    angle=min(width/fx,height/fy)
    if not math.isfinite(angle) or angle<=0:raise ValueError('invalid subject span')
    z=float(base[subject].median())
    length=z*angle
    if not math.isfinite(length) or length<=0:raise ValueError('invalid subject reference length')
    return angle,length,[height,width]


@torch.no_grad()
def propose(dp2,human,alpha,K,*,normals=None,strength=.5,steps=16,max_log=.015,jump=.08,mode="legacy",band_fractions=(.005,.025),relief_fraction=.01):
    if dp2.ndim!=2 or min(dp2.shape)<3 or dp2.dtype not in (torch.float32,torch.float64):raise ValueError('invalid depth grid')
    if any(v.shape!=dp2.shape or v.dtype!=dp2.dtype or v.device!=dp2.device for v in (human,alpha)):raise ValueError('aligned tensors required')
    if K.shape!=(3,3) or K.dtype!=dp2.dtype or K.device!=dp2.device or not bool(torch.isfinite(K).all()) or not bool((K.diag()[:2]>0).all()) or not bool((K[2]==K.new_tensor([0,0,1])).all()) or K[1,0]!=0:raise ValueError('invalid intrinsics')
    if not 0<=strength<=1 or not 0<max_log<=.03 or not 0<jump<=.12 or type(steps) is not int or not 1<=steps<=64:raise ValueError('invalid detail settings')
    if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
    if normals is not None and (normals.shape!=(*dp2.shape,3) or normals.dtype!=dp2.dtype or normals.device!=dp2.device):raise ValueError('aligned normals required')
    if mode not in ('legacy','subject_relative'):raise ValueError('unknown detail mode')
    if len(band_fractions)!=2 or not 0<band_fractions[0]<band_fractions[1]<=.1 or not 0<relief_fraction<=.03:raise ValueError('invalid subject relative settings')
    if mode=='subject_relative' and float(K[0,1])!=0:raise ValueError('subject relative mode requires zero skew')
    subject=(alpha>.8)&torch.isfinite(human)&(human>0)
    if int(subject.sum())<128:raise ValueError('insufficient visible human support')
    # Use SAPIENS shape as the reference; only a *uniform* relative scale may be fitted.
    agreement=depth_agreement(dp2,human,alpha)
    base=torch.where(subject,human,float('nan'))
    delta=torch.zeros_like(dp2); support=torch.zeros_like(subject)
    report=dict(detail_mode=mode,method='sapiens_first_graph_detail_v1',cross_source=agreement,relative_scale_applied=False,
                normal_gate='not_supplied_diagnostic_only' if normals is None else 'not_evaluated',
                metric_validated=False,independent_view_validated=False,geometry_published=False,
                strength=strength,diffusion_steps=steps,max_log_bound=max_log,jump=jump,
                bands='graph diffusion iterations on processed pixels; not physical wavelengths',
                subject_pixels=int(subject.sum()))
    if not agreement['accepted']:
        report.update(status='sapiens_only_unaligned_scale',reason=agreement['reason'],detail_pixels=0,max_abs_log_detail=0.)
        return dict(sapiens=base,hybrid=base.clone(),log_detail=delta,admitted=support),report
    offset=agreement['log_scale'];base=base*math.exp(offset);report['relative_scale_applied']=True
    lengths=None; absolute_cap=None
    if mode=='subject_relative':
        angle,length,span=subject_scale(subject,base,K)
        lengths=[(float(K[0,0])*angle*f,float(K[1,1])*angle*f) for f in band_fractions]
        absolute_cap=length*relief_fraction
        report.update(method='sapiens_first_subject_band_v2',bands='screened graph band-pass on subject-relative normalized camera-plane lengths',subject_robust_hw=span,subject_normalized_span=angle,reference_length_relative_units=length,relief_fraction=relief_fraction,max_axial_displacement_relative_units=absolute_cap,band_fractions=list(band_fractions),screening_lengths_px=lengths,scale_is_metric=False)
    weight,local=depth_admission(dp2,human,alpha,offset,jump=jump,screening_lengths=lengths)
    report['local_admission']=local
    if local.get('reason')=='context_solver_rejected':
        report.update(status='sapiens_only_filter_rejected',reason=local['reason'],detail_pixels=0,max_abs_log_detail=0.)
        return dict(sapiens=base,hybrid=base.clone(),log_detail=delta,admitted=support),report
    valid=subject&(weight>0)&torch.isfinite(dp2)&(dp2>0)
    b=torch.where(valid,base,1.).log();d=torch.where(valid,dp2,1.).log()
    residual=torch.where(valid,d-b,0.)
    def edge(a,c):
        db=(b[a]-b[c]).abs();dd=(d[a]-d[c]).abs()
        ok=valid[a]&valid[c]&(db<jump)&(dd<jump)
        return ok,ok.to(d.dtype)*torch.minimum(weight[a],weight[c])*torch.exp(-((db/jump).square()+(dd/jump).square()))
    ex,wx=edge((slice(None),slice(None,-1)),(slice(None),slice(1,None)))
    ey,wy=edge((slice(None,-1),slice(None)),(slice(1,None),slice(None)))
    degree=_degree(wx,wy)
    # Require all four direct edges, protecting silhouette, missing samples and depth jumps.
    interior=valid&(_degree(ex.to(d.dtype),ey.to(d.dtype))==4)
    # No rejected samples or cross-discontinuity taps may seed the diffusion.
    if mode=='legacy':
        smooth=residual.clone()
        for _ in range(steps):smooth=smooth+.20*(_sum_edges(smooth,wx,wy)-degree*smooth)
        band=residual-smooth
    else:
        # Difference of two screened lowpasses rejects the DC and attenuates
        # the finest (potentially aliased) residual. Same normalized scale at
        # each raster resolution; still not exact discretization invariance.
        fields=[];solves=[]
        for sx,sy in lengths:
            field,info=screened_lowpass(residual,wx,wy,sx,sy);solves.append(info);fields.append(field)
        report['band_solves']=solves
        if not all(info['converged'] for info in solves) or not all(bool(torch.isfinite(v).all()) for v in fields):
            report.update(status='sapiens_only_filter_rejected',reason='band_solver_rejected',detail_pixels=0,max_abs_log_detail=0.)
            return dict(sapiens=base,hybrid=base.clone(),log_detail=delta,admitted=support),report
        band=fields[0]-fields[1]
    delta=torch.where(interior,(strength*alpha*weight*(degree/4)*band).clamp(-max_log,max_log),0.)
    if absolute_cap is not None:
        # Bound actual axial displacement, not just its ratio to distance.
        # Invariant to a common rescale of both sources, but not a metric cap.
        ratio=(absolute_cap/torch.where(subject,base,1.)).clamp_max(.5)
        delta=torch.minimum(torch.maximum(delta,torch.log1p(-ratio)),torch.log1p(ratio))
    if normals is not None:
        trial=base*delta.exp()
        admitted,compared,improved=_normal_gate(base,trial,alpha,normals,K,interior,jump)
        # Require a full supporting stencil so isolated accepted samples cannot seed detail.
        neighbors=_degree((admitted[:,:-1]&admitted[:,1:]).to(d.dtype),(admitted[:-1,:]&admitted[1:,:]).to(d.dtype))
        delta=torch.where(admitted&(neighbors==4),delta,0.)
        # Re-evaluate the actual candidate, including all neighboring stencils.
        # Remove only edits touching a failed stencil. Monotone pruning cannot
        # introduce new edited pixels; re-check after each prune because removing
        # a correction changes adjacent normals. Whole-transaction fallback is
        # retained if a bounded number of passes cannot certify the remainder.
        def affected_pixels(changed):
            affected=changed.clone()
            affected[:,1:]|=changed[:,:-1];affected[:,:-1]|=changed[:,1:]
            affected[1:,:]|=changed[:-1,:];affected[:-1,:]|=changed[1:,:]
            return affected
        initial_changed=int((delta!=0).sum()); conflicts=0; passes=0
        for i in range(9):
            final,comp2,final_improved=_normal_gate(base,base*delta.exp(),alpha,normals,K,interior,jump)
            # Include even tiny nonzero changes in the transaction check.
            affected=affected_pixels(delta!=0)
            bad=affected&(~final|~comp2)
            if i==0:conflicts=int(bad.sum())
            if not bool(bad.any()):break
            if i==8:break
            delta=torch.where(affected_pixels(bad),0.,delta);passes+=1
        rejected=bool(bad.any())
        if rejected:delta.zero_()
        report.update(normal_gate='rolled_back' if rejected else ('candidate_corroborated' if bool((delta.abs()>1e-7).any()) else 'no_supported_detail'),normal_comparable_pixels=int(compared.sum()),normal_initial_admitted=int(admitted.sum()),normal_initial_improved=int(improved.sum()),normal_initial_conflicts=conflicts,normal_pruning_passes=passes,normal_pruned_pixels=initial_changed-int((delta!=0).sum()),normal_final_conflicts=0 if rejected else int(bad.sum()),normal_unresolved_conflicts_before_rollback=int(bad.sum()) if rejected else 0,normal_final_improved_affected=0 if rejected else int((final_improved&affected).sum()))
    support=delta.abs()>1e-7
    hybrid=base*delta.exp()
    if not bool((torch.isfinite(hybrid[subject])&(hybrid[subject]>0)).all()):raise ValueError('nonfinite anatomy candidate')
    report.update(status='diagnostic_candidate' if bool(support.any()) else 'sapiens_only',detail_pixels=int(support.sum()),max_abs_log_detail=float(delta.abs().max()),max_abs_detail_m=float((hybrid[subject]-base[subject]).abs().max()),interior_pixels=int(interior.sum()))
    if absolute_cap is not None:report['max_abs_axial_displacement_relative_units']=report['max_abs_detail_m']
    return dict(sapiens=base,hybrid=hybrid,log_detail=delta,admitted=support),report

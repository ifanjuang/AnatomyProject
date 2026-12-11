"""Opt-in single-view human ray transaction; no topology change.
Finite support guard, shared camera and masks, fixed target depth prior.
Expected rendered Z is a diagnostic, not measured front-surface geometry.
"""
import numpy as np
import torch
from dataclasses import replace
from transaction_core import Rule, TransactionCore
from transaction_runner import contract_id
from transaction_session import RasterEvaluator


def _replace(g, **fields):
    return g._replace(**fields) if hasattr(g,'_replace') else replace(g,**fields)


def srgb_to_linear(x):
    x=np.asarray(x,dtype=np.float32)/255.
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


@torch.no_grad()
def eligible(g, reference, admission, focal, *, check_center=True):
    """Conservative finite 2-sigma projected support; coarse tiles may reject extra GS."""
    from surface_evidence import surface_evidence
    from camera_contract import intrinsics
    p=g.mean_vectors[0].float(); s=g.singular_values[0].float(); q=g.quaternions[0].float()
    r=torch.as_tensor(reference,device=p.device,dtype=p.dtype)
    a=torch.as_tensor(admission,device=p.device,dtype=p.dtype)
    if r.shape!=a.shape or r.ndim!=2:raise ValueError('invalid admission grid')
    # Only full admission; attenuation zones and unknown pixels are protected.
    masked=torch.where(torch.isfinite(a)&(a>=.999),r,float('nan'))
    K=torch.as_tensor(intrinsics(focal,r.shape),device=p.device,dtype=p.dtype)
    e=surface_evidence(p,s,q,masked,K,radius=2.,normal_jump=.08)
    return (e['footprint_bound_valid'] & (e['footprint_missing_bound']==0) &
            (e['footprint_max_log_jump_bound']<=.08) &
            ((e['surface_center_log_error_subpixel']<=.08) if check_center else torch.ones_like(e['footprint_bound_valid'])) &
            (e['relative_axial_support']<=.15))


def select(baseline, propose, evaluate, contract, *, strengths=(.5,.25,.125), candidate_gate=None):
    """Functional transaction on immutable geometry; reject invalid evaluations."""
    if not strengths or any(not np.isfinite(s) or not 0<s<=1 for s in strengths):raise ValueError('invalid transaction strengths')
    initial=evaluate(baseline)
    if initial['alpha_mean']<.01:raise ValueError('insufficient baseline coverage')
    rules={k:Rule('min',v,v) for k,v in dict(mse=.00005,mae=.001,gradient_mae=.002,depth_fixed_log_error=0.,protected_depth_error=.002).items()}
    for key in initial:
        if key.endswith(('alpha_mean','opaque_fraction','depth_valid_fraction')):rules[key]=Rule('max',.005,.005)
        elif key.startswith('tile_') and key.endswith('_mse'):rules[key]=Rule('min',.0025,.0025)
        elif key.endswith('_protected_depth_error'):rules[key]=Rule('min',.005,.005)
    gate=TransactionCore(initial,rules,contract_id=contract)
    report=dict(status='rollback',baseline=dict(gate.original),attempts=[],strength=0.,contract=contract)
    for strength in strengths:
        try:
            candidate=propose(strength)
            metrics=evaluate(candidate)
            reasons=list(gate.evaluate(metrics,contract_id=contract,revision=0))
            if initial['depth_fixed_log_error']-metrics['depth_fixed_log_error']<=1e-5:reasons.append('no_depth_prior_gain')
            extra=None
            if not reasons and candidate_gate is not None:
                extra=candidate_gate(candidate)
                if not extra['accepted']:
                    reasons.extend('candidate:'+r for r in extra['reasons'])
                    if not reasons: reasons.append('candidate_gate_rejected')
            attempt=dict(strength=strength,metrics=dict(gate._snapshot(metrics)),reasons=reasons)
            if extra is not None: attempt['candidate_gate']=extra
            report['attempts'].append(attempt)
            if not reasons:
                gate.commit(metrics,contract_id=contract,revision=0)
                report.update(status='accepted',strength=strength)
                return candidate,report
        except (ValueError,RuntimeError) as exc:
            report['attempts'].append(dict(strength=strength,reasons=['evaluation_failed'],error=str(exc)))
    return baseline,report


@torch.no_grad()
def apply(g, reference, hybrid, admission, rgb, focal, *, backend=None, transport_mode="similarity", allowed_rows=None, candidate_gate=None, strengths=(.5,.25,.125), coherent_edges=None, row_diagnostics=None):
    if transport_mode not in ("similarity","hybrid","hybrid-torch","coherent-graph"):raise ValueError("unknown transport mode")
    from guarded_ray import GuardedRay
    from raster_backend import RasterBackend
    from refine_direct import camera_for_resize
    from render_metrics import measure
    r,t,a=map(lambda x:np.asarray(x,dtype=np.float32),(reference,hybrid,admission))
    if r.shape!=t.shape or r.shape!=a.shape or rgb.shape!=(*r.shape,3):raise ValueError('unaligned transaction inputs')
    if not np.isfinite(a).all() or np.any((a<0)|(a>1)):raise ValueError('invalid admission')
    mask=np.isfinite(r)&(r>0); active=mask&np.isfinite(t)&(t>0)&(a>=.999)
    if not active.any():return g,dict(status='rollback',reason='no_full_admission',strength=0.)
    allowed=eligible(g,r,a,focal)
    if transport_mode.startswith("hybrid") or transport_mode=="coherent-graph":allowed &= eligible(g,t,a,focal,check_center=False)
    if allowed_rows is not None:
        if allowed_rows.shape!=allowed.shape or allowed_rows.dtype!=torch.bool or allowed_rows.device!=allowed.device:
            raise ValueError("invalid row admission mask")
        allowed &= allowed_rows
    if not bool(allowed.any()):return g,dict(status='rollback',reason='no_eligible_gaussians',strength=0.)
    # Use full original depth for the guard, never interpolate across rejected pixels.
    warp=GuardedRay(np.where(active,r,np.nan),np.where(active,t,np.nan),focal)
    proposals={}
    if transport_mode=='coherent-graph':
        if coherent_edges is None:raise ValueError('coherent mode requires frozen graph')
        from coherent_transport import candidate
        def propose(strength):
            result,counts,codes=candidate(g,warp,allowed,coherent_edges,strength,lambda sub: eligible(sub,r,a,focal,check_center=False)&eligible(sub,t,a,focal,check_center=False))
            proposals[strength]=counts
            if row_diagnostics is not None:row_diagnostics(codes)
            return result
    elif transport_mode.startswith('hybrid'):
        ids=torch.where(allowed)[0]
        fields=('mean_vectors','singular_values','quaternions')
        native=[getattr(g,k) for k in fields]
        if transport_mode=='hybrid-torch':
            from hybrid_transport_torch import transport,TorchGuardedRay
            warp=TorchGuardedRay(warp,g.mean_vectors.device)
            arrays=[x[0,ids].detach().float() for x in native]
        else:
            from hybrid_transport import transport
            arrays=[x[0,ids].detach().float().cpu().numpy() for x in native]
        def propose(strength):
            *values,info=transport(warp,*arrays,strength=strength)
            status=torch.as_tensor(info['status'],device=ids.device)
            accepted=(status==1)|(status==2)
            changed_ids=ids[accepted]
            sub=_replace(g,**{k:torch.as_tensor(v,device=x.device,dtype=x.dtype)[accepted][None] for k,v,x in zip(fields,values,native)})
            # Recheck the new footprint: sigma points can shift the projected mean.
            if len(changed_ids):
                post=eligible(sub,r,a,focal,check_center=False)&eligible(sub,t,a,focal,check_center=False)
            else:post=torch.zeros(0,dtype=torch.bool,device=ids.device)
            dest=changed_ids[post]
            result={}
            for k,x in zip(fields,native):
                y=x.clone(); y[0,dest]=getattr(sub,k)[0,post]; result[k]=y
            codes=status[accepted][post]
            counts=dict(jacobian=int((codes==1).sum()),sigma=int((codes==2).sum()),rejected=int((status==3).sum()),invalid=int((status==4).sum()),post_support_rejected=int((~post).sum()),unchanged=int((status==0).sum()),changed=len(dest))
            proposals[strength]=counts
            if row_diagnostics is not None:
                full=torch.zeros(len(allowed),dtype=torch.uint8,device=ids.device);full[ids]=status.to(torch.uint8);full[changed_ids[~post]]=6
                row_diagnostics(full)
            if not len(dest):raise ValueError('no admissible hybrid transport')
            return _replace(g,**result)
    else:
        p=g.mean_vectors[0].detach().float().cpu().numpy()
        factor=torch.as_tensor(warp.factors(p,1.),device=g.mean_vectors.device,dtype=torch.float32)
        logfactor=torch.where(allowed,factor.log(),0.)
        if not bool((logfactor!=0).any()):return g,dict(status='rollback',reason='unchanged',strength=0.)
        def propose(strength):
            f=(logfactor*strength).exp()[None,:,None]
            proposals[strength]={'changed':int((logfactor!=0).sum())}
            return _replace(g,mean_vectors=g.mean_vectors*f,singular_values=g.singular_values*f)
    device=g.mean_vectors.device; h,w=r.shape
    raster=RasterBackend() if backend is None else backend
    K=camera_for_resize(focal,w,h,w,h); view=torch.eye(4,device=device)[None]; intr=torch.as_tensor(K,device=device,dtype=torch.float32)[None]
    options=dict(render_mode='RGB+ED',near_plane=1e-6,packed=True,rasterize_mode='classic')
    target=srgb_to_linear(rgb); prior=np.where(active,t,r); protected=mask&~active
    camera=dict(K=K.tolist(),width=w,height=h,view=np.eye(4).tolist())
    # Compare linear RGB with SHARP's native linear RGB; not exported sRGB SH coefficients.
    def render(state,*_):
        x=state['g']; p=x.mean_vectors[0].float(); q=x.quaternions[0].float(); s=x.singular_values[0].float(); o=x.opacities[0].reshape(-1).float(); c=x.colors[0].float()
        if c.shape!=p.shape or o.shape!=(len(p),) or not all(bool(torch.isfinite(v).all()) for v in (p,q,s,o,c)) or not bool(((q.norm(dim=1)-1).abs()<=1e-4).all()) or not bool((p[:,2]>0).all()&(s>0).all()&(o>0).all()&(o<1).all()&(c>=0).all()&(c<=1).all()):raise ValueError('invalid SHARP native Gaussian contract')
        R,A,_=raster(p,q,s,o,c,view,intr,w,h,**options)
        if R.shape!=(1,h,w,4) or A.shape!=(1,h,w,1):raise ValueError('invalid RGB+ED raster')
        return R[0,...,:3].cpu().numpy(),A[0,...,0].cpu().numpy(),R[0,...,3].cpu().numpy()
    # Reuse raster metrics and tile protections without copying the Gaussian tensors to CPU.
    # RasterEvaluator expects numeric array state for byte counts; use a fixed token and closure.
    token={'token':np.zeros(1,np.uint8)}
    current=[g]; outputs=[]
    def paired(*_):
        result=render({'g':current[0]}); outputs[:]=[result]; return result
    evaluator=RasterEvaluator(paired,camera,options,target,mask,prior,tile_size=64)
    def evaluate(x):
        current[0]=x; m=evaluator(token); rgb0,alpha,z=outputs[0]
        m['protected_depth_error']=measure(rgb0,alpha,target,protected,depth=z,target_depth=r)['depth_fixed_log_error'] if protected.any() else 0.
        # Require gain specifically on admitted depth, not the much larger protected region.
        m['depth_fixed_log_error']=measure(rgb0,alpha,target,active,depth=z,target_depth=t)['depth_fixed_log_error']
        for yy in range(0,h,64):
            for xx in range(0,w,64):
                sl=np.s_[yy:yy+64,xx:xx+64]; pm=protected[sl]
                if pm.any():
                    m[f'tile_{yy}_{xx}_protected_depth_error']=measure(rgb0[sl],alpha[sl],target[sl],pm,depth=z[sl],target_depth=r[sl])['depth_fixed_log_error']
        return m
    result,report=select(g,propose,evaluate,contract_id(camera,{**options,'active_mask_contract':contract_id({}, {},a,active,r),'color':'linear_rgb','transport_mode':transport_mode},target,mask,prior),candidate_gate=candidate_gate,strengths=strengths)
    for attempt in report['attempts']:
        if attempt['strength'] in proposals:attempt['transport']=proposals[attempt['strength']]
    report.update(eligible=int(allowed.sum()),changed=proposals.get(report['strength'],{}).get('changed',0) if report['status']=='accepted' else 0,count=g.mean_vectors.shape[1],support_sigma=2.,transport_mode=transport_mode,depth_kind='expected_camera_z',requires_independent_validation=True)
    return result,report

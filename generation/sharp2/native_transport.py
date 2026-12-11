"""7D: bounded, opt-in single-view native transport; no topology change.

The global similarity is the baseline; local correction is transactional.
Never publish as Enhanced or a calibrated reconstruction. Hidden/unsupported
rows are unchanged relative to the similarity baseline.
"""
from pathlib import Path
import numpy as np
import torch
from PIL import Image
from metric_integrity import digest
from native_visibility import masses, thickness, MIN_MASS
from enhanced_transaction import apply
from native_spatial import moments, _stats


def state(g):
    def cpu(t):return t[0].detach().cpu().numpy()
    return dict(ids=np.arange(g.mean_vectors.shape[1],dtype=np.int64),means=cpu(g.mean_vectors),scales=cpu(g.singular_values),quats=cpu(g.quaternions),colors=cpu(g.colors),opacities=cpu(g.opacities).reshape(-1))


# Experimental fail-closed pointwise protections; not physical error tolerances.
PROTECTED_LOG_MAX=.02
PROTECTED_LOG_P95=.002
PROTECTED_ALPHA_MAX=.02


def post_gate(before,after,maps):
    """Fixed support, plus pointwise protections outside the admission mask.

    Never drop a damaged pixel by recomputing the comparison mask on the
    candidate. Alpha protection includes previously uncovered background.
    """
    active=(maps['transport_admission']>=.999)&maps['fixed_support']
    prior=maps['prior'];target=maps['solver_target'];fixed=maps['fixed_support']
    reasons=[]
    if not bool(active.any()):return dict(accepted=False,reasons=['no_active_pixels'])
    for m in (before,after):
        if m['depth'].shape!=fixed.shape or m['support'].shape!=fixed.shape or m['alpha'].shape!=fixed.shape:
            raise ValueError('invalid post-gate map shape')
        if not bool(torch.isfinite(m['alpha']).all()&(m['alpha']>=0).all()&(m['alpha']<=1.00001).all()):
            raise ValueError('invalid post-gate alpha')
    if bool((fixed&~before['support']).any()):reasons.append('similarity_lost_fixed_support')
    if bool((fixed&~after['support']).any()):reasons.append('lost_fixed_support')
    protected=before['support']&~active
    if bool((protected&~after['support']).any()):reasons.append('lost_protected_support')
    result={}
    def err(z,t,mask):
        x,y=z[mask],t[mask]
        if not bool((torch.isfinite(x)&torch.isfinite(y)&(x>0)&(y>0)).all()):
            raise ValueError('invalid depth on frozen post-gate support')
        e=(x.log()-y.log()).abs();r=_stats(e)
        r['max']=float(e.max()) if e.numel() else None
        return r
    for name,t,mask in [('target',target,active),('dp2',prior,active),('protected',before['depth'],protected)]:
        a,b=err(before['depth'],t,mask),err(after['depth'],t,mask)
        result[name]=dict(before=a,after=b)
        if not a['count']:
            if name!='protected':reasons.append('missing_'+name)
            continue
        if name=='target' and b['median']>=a['median']-1e-5:reasons.append('no_log_target_gain')
        if name!='protected' and any(b[k]>a[k]+1e-5 for k in ('median','p95','p99')):reasons.append(name+'_regression')
        if name=='protected' and (b['p95']>PROTECTED_LOG_P95 or b['max']>PROTECTED_LOG_MAX):reasons.append('protected_log_depth_changed')
    delta=(before['alpha'][~active]-after['alpha'][~active]).abs()
    result['protected_alpha']=dict(count=int(delta.numel()),max=float(delta.max()) if delta.numel() else None,
        above_limit=int((delta>PROTECTED_ALPHA_MAX).sum()))
    if result['protected_alpha']['above_limit']:reasons.append('protected_alpha_changed')
    return dict(accepted=not reasons,reasons=reasons,errors=result,limits=dict(protected_log_max=PROTECTED_LOG_MAX,
        protected_log_p95=PROTECTED_LOG_P95,protected_alpha_max=PROTECTED_ALPHA_MAX))


def execute(g,vertices,grid,f,hw,backend,maps,report,inputs,hashes,out,frame,*,publish=True,regional=False,perspective_options=None,coherent=False):
    from enhanced_ply import write, inspect
    from gaussian_store import GaussianStore
    out=Path(out)
    report['transport_executed']=False
    report['native_transport']=decision=dict(status='rollback',reason='scale_or_solver_rejected',metric_validated=False,
        independent_view_validated=False,topology_changed=False)
    if regional:
        decision['regional_experiment']=True
        if perspective_options is not None:decision['perspective_audit']=dict(status='skipped_no_candidate')
        decision['reason']='regional_proposal_rejected'
        if report.get('regional_proposal',{}).get('status')!='numerical_proposal':return
        scale=report['regional_proposal']['scale']
        publish=False
    else:
        if not report['scale_candidate_admitted'] or not report['solver'].get('guidance_applied'):return
        scale=report['agreement']['relative_scale']
    baseline=g._replace(mean_vectors=g.mean_vectors*scale,singular_values=g.singular_values*scale)
    def render(x):
        m=moments(x.mean_vectors[0],x.quaternions[0],x.singular_values[0],x.opacities[0],grid,f,hw,backend)
        return thickness(x,m,f,hw,backend)
    before=render(baseline)
    fixed=maps['fixed_support']
    if bool((fixed&~before['support']).any()):
        decision['reason']='similarity_lost_fixed_support';return
    expected=maps['native_depth'][fixed]*scale
    if not torch.allclose(before['depth'][fixed],expected,rtol=2e-3,atol=1e-5):
        decision['reason']='similarity_raster_mismatch';return
    active=(maps['transport_admission']>=.999)&maps['fixed_support']&before['support']
    # Full support only. No local deformation on rows without actual admitted mass.
    a=torch.where(active,maps['transport_admission'],0.)
    maps['transport_admission_screened']=a
    evidence=masses(baseline,active,f,hw,backend)
    allowed=evidence['allowed']
    np.savez_compressed(out/'row_visibility.npz',**{k:v.detach().cpu().numpy() for k,v in evidence.items()})
    decision.update(scale=scale,visible_rows=int((evidence['total_mass']>=MIN_MASS).sum()),admitted_rows=int(allowed.sum()),
        row_visibility_sha256=digest(out/'row_visibility.npz'),reason='no_admitted_rows')
    if not bool(allowed.any()):return
    with Image.open(inputs['image']) as im:rgb=np.asarray(im.convert('RGB'))
    def cpu(x):return x.detach().cpu().numpy()
    # Existing transaction handles finite support, covariance transport and RGB/ED checks.
    report['transport_executed']=True
    from relief_guard import evaluate as check_relief,retry_target
    from camera_contract import intrinsics
    visible=evidence['total_mass']>=MIN_MASS
    original_target=maps['solver_target']; actual_target=original_target
    affected=[None]; row_codes=[None]
    if coherent and not regional:raise ValueError('coherent graph is regional experimental only')
    if coherent:
        from coherent_transport import graph
        coherent_edges=graph(baseline,grid,f,hw,visible)
        decision['coherent_graph']=dict(edges=len(coherent_edges[0]),mode='bounded radial similarity fallback',edge_budget=.008,protected_rows_are_anchors=True)
    else:coherent_edges=None
    def candidate_gate(candidate):
        gate=post_gate(before,render(candidate),{**maps,'transport_admission':a})
        if gate['accepted']:
            relief,bad=check_relief(baseline,candidate,grid,f,hw,visible,row_codes[0])
            gate['relief_guard']=relief
            if not relief['accepted']:
                affected[0]=bad
                gate['accepted']=False;gate['reasons']+=relief['reasons']
        return gate
    # Evaluate the strongest default proposal first. If only the 3D geometry
    # gate rejects it, rerun transport on a locally attenuated field before
    # reducing the global strength. All retries start from the same baseline.
    attempts=[]
    def trial(target,strengths,variant,mode="hybrid-torch"):
        affected[0]=None;row_codes[0]=None
        result,tx=apply(baseline,cpu(maps['solver_reference']),cpu(target),cpu(a),rgb,f,
            backend=backend,transport_mode=mode,allowed_rows=allowed,candidate_gate=candidate_gate,strengths=strengths,
            coherent_edges=coherent_edges,row_diagnostics=lambda codes:row_codes.__setitem__(0,codes))
        for entry in tx.get('attempts',[]):entry['variant']=variant
        attempts.append(dict(variant=variant,transaction=tx))
        return result,tx
    result,tx=trial(original_target,(.5,),'original')
    initial_affected=affected[0]
    if coherent and tx['status']!='accepted':
        result,tx=trial(original_target,(.5,.25,.125),'coherent_graph','coherent-graph')
        # A conservative graph can leave too little depth gain. Preserve the
        # already-qualified 7F candidates, seeded from the ORIGINAL rejection.
        if tx['status']!='accepted':affected[0]=initial_affected
    if tx['status']!='accepted' and affected[0] is not None:
        K=torch.as_tensor(intrinsics(f,hw),device=a.device,dtype=a.dtype)
        reduced,attenuation=retry_target(maps['solver_reference'],original_target,active,K,baseline,affected[0])
        if reduced is not None:
            maps['local_retry_attenuation']=attenuation
            maps['local_retry_affected_rows']=torch.as_tensor(affected[0],device=a.device)
            decision['local_retry']=dict(affected_rows=int(affected[0].sum()),attenuated_pixels=int((attenuation<1).sum()),role='same baseline, bounded graph halo, original target rechecked')
            result,tx=trial(reduced,(.5,),'local_attenuation')
            if tx['status']=='accepted':actual_target=reduced
    if tx['status']!='accepted':result,tx=trial(original_target,(.25,.125),'global_reduction')
    # Keep every rejected attempt and its exact proposal variant.
    tx={**tx,'attempts':[v for trial_report in attempts for v in trial_report['transaction'].get('attempts',[])],
        'trials':[dict(variant=t['variant'],status=t['transaction']['status'],reason=t['transaction'].get('reason'),eligible=t['transaction'].get('eligible'),transport_mode=t['transaction'].get('transport_mode')) for t in attempts]}
    decision.update(transaction=tx,reason='transaction_rejected')
    if tx['status']!='accepted':return
    for k in ('mean_vectors','singular_values','quaternions'):
        if not torch.equal(getattr(result,k)[0,~allowed],getattr(baseline,k)[0,~allowed]):raise ValueError('protected row changed')
    if not torch.equal(result.colors,g.colors) or not torch.equal(result.opacities,g.opacities):raise ValueError('appearance changed')
    gate=tx['attempts'][-1]['candidate_gate'];decision.update(log_moment_gate=gate)
    if not gate['accepted']:raise ValueError('accepted transaction lacks accepted candidate gate')
    from deformation_audit import audit
    edge_maps={}
    decision['deformation_audit']=audit(baseline,result,grid,f,hw,visible=evidence['total_mass']>=MIN_MASS,edge_maps=edge_maps)
    from jacobian_audit import audit as audit_differential
    if tx['transport_mode']=='coherent-graph':
        factor=result.mean_vectors[0,:,2]/baseline.mean_vectors[0,:,2]
        decision['jacobian_audit']=dict(status='not_applicable_row_similarity',changed_rows=int((factor!=1).sum()),role='discrete graph correction; no analytic differential claimed')
        row_maps=dict(row_log_factor=cpu(factor.log()),changed=cpu(factor!=1))
    else:
        decision['jacobian_audit'],row_maps=audit_differential(baseline,result,cpu(maps['solver_reference']),
            cpu(actual_target),cpu(a),f,tx['strength'])
    maps['transport_target_used']=actual_target
    from relief_audit import audit as audit_relief
    decision['relief_audit'],relief_maps=audit_relief(baseline,result,grid,edge_maps['edge_class'])
    audit_path=out/'deformation_audit.npz'
    with audit_path.open('xb') as handle:
        np.savez_compressed(handle,**{k:v.numpy() for k,v in edge_maps.items()},**row_maps,**relief_maps)
    decision['deformation_artifact']=dict(path=audit_path.relative_to(out).as_posix(),sha256=digest(audit_path),
        row_layout='native LHW; right/down edges; projected angles 0,-15,+15',grid_lhw=list(grid),
        schema='sharp2.deformation_audit/2')
    original,final=state(g),state(result);GaussianStore.validate(final)
    if any(digest(p)!=hashes[k] for k,p in inputs.items()):raise ValueError('source changed during transport')
    if regional:
        decision.update(status='regional_diagnostic_candidate',reason='experimental_only')
        if perspective_options is not None:
            from perspective_audit import audit as orbit_audit
            from perspective_audit import probe_camera_contract
            from metric_artifacts import atomic_manifest
            folder=out/'regional_perspective';folder.mkdir()
            orbit_probe=probe_camera_contract(backend,str(g.mean_vectors.device))
            summary=orbit_audit(baseline,result,visible,f,hw,backend,folder,**perspective_options)
            summary.update(status='diagnostic_complete',metric_validated=False,independent_view_validated=False,geometry_published=False,
                role='in-memory regional experiment relative to hypothetical similarity',orbit_probe=orbit_probe)
            atomic_manifest(folder/'report.json',summary)
            decision['perspective_audit']=dict(status='diagnostic_complete',path='regional_perspective/report.json',sha256=digest(folder/'report.json'),executed_views=summary['executed_views'])
        return
    if not publish:
        decision.update(status='test_candidate_only',reason='injected_backend');return
    dest=out/'native_transport'/f'{frame}.ply';dest.parent.mkdir()
    write(dest,final,f,hw[1],hw[0],source_vertices=vertices,original_state=original)
    inspect(dest,f,hw[1],hw[0],mmap=False)
    decision.update(status='accepted_single_view_candidate',reason='accepted',path=dest.relative_to(out).as_posix(),sha256=digest(dest))
    report['geometry_published']=True

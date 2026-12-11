"""Opt-in single-source regional experiment; no metric admission or PLY export.

The global agreement remains immutable. One hypothetical similarity is used
for ALL rows. Incompatible regions are unknown, not proved erroneous. Native
raster moments are proxy surfaces, not independent metric observations.
"""
import torch
from cross_source import depth_agreement
from local_admission import depth_admission
from robust_fusion import solve
from fusion_presets import resolve
from multisource_job import transport_support
from deformation_field import build
from relief_field import weights, graph_falloff


@torch.no_grad()
def propose(native, prior, fixed, K, *, subject=None, observations=(), normal=None, image_sha256=None):
    if fixed.dtype != torch.bool or fixed.shape != native.shape or fixed.device != native.device:
        raise ValueError('invalid native support')
    if subject is not None and (subject.shape != fixed.shape or subject.dtype != torch.bool or subject.device != fixed.device):
        raise ValueError('invalid aligned subject support')
    if prior.shape != native.shape or prior.device != native.device or prior.dtype != native.dtype:
        raise ValueError('invalid aligned prior')
    valid = fixed & torch.isfinite(native) & (native > 0) & torch.isfinite(prior) & (prior > 0)
    selected = valid if subject is None else valid & subject
    scope = torch.isfinite(prior) & (prior > 0)
    if subject is not None:scope &= subject
    coverage=float(selected.sum())/max(1,int(scope.sum()))
    agreement = depth_agreement(prior, native, selected.to(native.dtype))
    report = dict(status='rollback', reason='insufficient_regional_scale_evidence',
        agreement=agreement, metric_validated=False, independent_view_validated=False,
        geometry_publication_allowed=False, subject_conditioned=subject is not None,
        selected_pixels=int(selected.sum()), scope_coverage=coverage, scale_role='one hypothetical global similarity, not calibration')
    maps = {'regional_selected': selected}
    # Only the existing disagreement rejection may enter this alternative.
    # Missing support, implausible scales and too few independent tiles stay rejected.
    if agreement['reason'] not in ('compatible_relative_prior', 'spatial_depth_disagreement') or agreement['eligible_regions'] < 4 or coverage < .15:
        return report, maps
    scale = agreement['relative_scale']; limit = agreement['thresholds']['max_region_log_error']
    region = torch.zeros_like(selected); n = 0
    for entry in agreement['regions']:
        if entry['usable'] and abs(entry['residual_log_scale']) <= limit:
            y,x,Y,X = entry['box_yxyx']; region[y:Y,x:X] = True; n += 1
    region &= selected
    report.update(scale=scale, compatible_regions=n, compatible_pixels=int(region.sum()),
        incompatible_or_unknown_pixels=int((selected & ~region).sum()),
        region_role='agreement subset, not certainty or independent evidence')
    maps['regional_compatible'] = region.clone()
    if n < 4 or int(region.sum()) < 128:
        return report, maps
    ref = torch.where(valid, native * scale, float('nan'))
    guidance=prior
    normal_field=None
    if observations:
        from geometry_evidence import collect,collect_normals
        # Compare external providers to DP2, NOT to SHARP. Agreement is only
        # corroboration of a hypothesis, never independent metric evidence.
        external=collect(prior,K,image_sha256,observations,anatomical=True)
        seen=(external['source_count']>0)&(external['weight']>0)&~external['conflict']&~external['local_rejection']
        # Never bypass existing local admission, or fill unknown pixels.
        corroborated=selected&seen
        conflict=selected&(external['conflict']|external['local_rejection'])
        added=corroborated&~region
        region=(region|corroborated)&~conflict
        guidance=torch.where(corroborated,(.5*(prior.log()+external['target'].log())).exp(),prior)
        report['external_evidence']=dict(report=external['report'],corroborated_pixels=int(corroborated.sum()),
            additional_region_pixels=int(added.sum()),blocked_pixels=int(conflict.sum()),role='model agreement relative to DP2; no metric truth')
        maps.update(regional_external_corroborated=corroborated,regional_external_conflict=conflict,
                    regional_external_source_count=external['source_count'],regional_fused_prior=guidance)
    elif normal is not None:
        raise ValueError('external normals require validated source observations')
    # Do NOT re-estimate an offset on the subset. DP2 is the target at the
    # frozen common similarity; local admission remains the existing gate.
    w, local = depth_admission(ref, guidance, region.to(native.dtype), 0.)
    report['local_admission'] = local
    # Directional edge weights derived from reference 3D chords, not texture.
    # Graph cuts are NOT promoted to full admission; no interpolation across cuts.
    if normal is not None:
        from geometry_evidence import NormalObservation
        from dataclasses import replace
        normals=(normal,) if isinstance(normal,NormalObservation) else tuple(normal)
        families=set();normal_reports=[];fields=[];masks=[]
        for observation in normals:
            if observation.family in families:raise ValueError('duplicate normal family')
            families.add(observation.family)
            sources=[entry for entry in external['report']['sources'] if entry['family']==observation.family]
            if len(sources)!=1:raise ValueError('normal family must have a matching depth source')
            bit=sources[0]['bit']
            matched=corroborated&((external['source_bits']&bit)!=0)
            if not bool(matched.any()):continue
            observation=replace(observation,support=torch.where(matched,observation.support,0.))
            field,mask,nreport=collect_normals(ref,K,image_sha256,dict(target=guidance,weight=w),observation)
            fields.append(field);masks.append(mask);normal_reports.append(nreport)
        if fields:
            accum=torch.zeros_like(fields[0]); count=torch.zeros_like(ref)
            conflict_n=torch.zeros_like(region)
            for i,(field,mask) in enumerate(zip(fields,masks)):
                for j in range(i):
                    conflict_n |= mask&masks[j]&((field*fields[j]).sum(-1)<.9659258263) # 15 degrees
                accum+=torch.where(mask[...,None],field,0.);count+=mask
            normal_mask=(count>0)&~conflict_n
            normal_field=torch.where(normal_mask[...,None],accum/accum.norm(dim=-1,keepdim=True).clamp_min(1e-8),float('nan'))
            report['external_normal']=dict(sources=normal_reports,admitted=int(normal_mask.sum()),conflict=int(conflict_n.sum()),role='camera-facing plane constraints, not independent metric evidence')
            maps['regional_external_normal_admitted']=normal_mask
            maps['regional_external_normal_conflict']=conflict_n
    geom = weights(ref, guidance, K, w > 0)
    edges = geom['edge_x'], geom['edge_y']
    if observations:
        # Do not let fusion average away a source jump, nor propagate across a
        # change of available evidence. DP2-only edges are unchanged.
        ex=(~corroborated[:,:-1]&~corroborated[:,1:])|external['edge_x']
        ey=(~corroborated[:-1]&~corroborated[1:])|external['edge_y']
        edges=edges[0]&ex,edges[1]&ey
    taper = graph_falloff(w > 0, *edges, geom['cost_x'], geom['cost_y'], feature=geom['feature'])
    # Separate reliability/admission from correction magnitude.
    anchor = taper * (1. - .75 * geom['feature'])
    target, solver = solve(ref, guidance, region.to(native.dtype), K, w, 0.,
        resolve('preserve-detail')['settings'], normals=normal_field, edge_mask=edges,
        edge_weight=(geom['weight_x'], geom['weight_y']), anchor_weight=anchor)
    admission = transport_support(dict(weight=w, edge_x=edges[0], edge_y=edges[1]))
    # Require immutable output outside region even in numerical failure paths.
    target = torch.where(region & (w > 0), target, ref)
    maps.update(solver_reference=ref, solver_target=target, transport_admission=admission,
        regional_local_weight=w, regional_anchor_weight=anchor, regional_falloff=taper,
        regional_feature=geom['feature'], regional_edge_x=edges[0], regional_edge_y=edges[1],
        regional_weight_x=geom['weight_x'], regional_weight_y=geom['weight_y'],
        **build(ref,target,admission))
    report.update(solver=solver, full_admission_pixels=int((admission>=.999).sum()),
        directional_weight_policy=geom['report'], reason=solver['reason'])
    if solver['guidance_applied'] and report['full_admission_pixels'] >= 128:
        report.update(status='numerical_proposal', reason='regional_candidate_only')
    else:
        report['reason']='insufficient_full_admission_or_solver_failure'
    return report,maps

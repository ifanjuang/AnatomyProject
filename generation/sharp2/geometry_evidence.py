"""Experimental multi-source *aligned* axial depth evidence, not metric truth.

Native provider adapters and reprojection must run first. This module accepts
explicit caller attestations, not raw predictions or a camera recovery request.
One observation per declared correlated model family; no vote multiplication.
Reuse existing relative alignment, local admission and screened solver.
"""
from dataclasses import dataclass
import math
import re
import torch
from cross_source import depth_agreement
from local_admission import depth_admission, normal_admission


@dataclass(frozen=True)
class DepthObservation:
    source_id: str
    family: str
    revision: str
    image_sha256: str
    intrinsics: torch.Tensor
    depth: torch.Tensor
    support: torch.Tensor
    # Attestation of aligned integer-center OpenCV camera axial Z in metres.
    # This is not a replacement for adapter reprojection validation.
    projection_validated: bool


@dataclass(frozen=True)
class NormalObservation:
    source_id: str
    family: str
    revision: str
    image_sha256: str
    intrinsics: torch.Tensor
    normals: torch.Tensor
    support: torch.Tensor
    # Caller attests signed geometric XYZ in aligned OpenCV camera axes.
    # Not tangent-space appearance normals or raw encoded RGB.
    projection_validated: bool


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


@torch.no_grad()
def collect(reference, K, image_sha256, observations, *, conflict_log=.08, anatomical=False):
    """Return advisory depth anchors, separate support/disagreement and graph cuts.

    Weights are bounded heuristic admission scores, not probabilities. Only
    already aligned, independently admitted sources can propose a correction.
    A rejected locally valid observation from a globally compatible source
    blocks competing corrections; missing observations are not negative votes.
    No filling of invalid reference pixels. No multiplication of evidence by
    number of agreeing sources. Streaming reductions avoid a source stack.
    """
    if reference.ndim != 2 or min(reference.shape) < 2 or reference.dtype not in (torch.float32, torch.float64):
        raise ValueError('invalid reference grid')
    if K.shape != (3,3) or K.device != reference.device or K.dtype != reference.dtype or not bool(torch.isfinite(K).all() & (K.diag()[:2]>0).all() & (K[2]==K.new_tensor([0,0,1])).all() & (K[1,0]==0)):
        raise ValueError('invalid reference camera')
    if not _digest(image_sha256) or not math.isfinite(conflict_log) or not 0 < conflict_log <= .2:
        raise ValueError('invalid reference identity or conflict threshold')
    observations = tuple(observations)
    if not 1 <= len(observations) <= 4:
        raise ValueError('expected 1..4 aligned observations')
    families, ids = set(), set()
    for o in observations:
        if not isinstance(o, DepthObservation) or any(not isinstance(s,str) or not s.strip() for s in (o.source_id,o.family,o.revision)):
            raise ValueError('invalid source provenance')
        if o.family in families or o.source_id in ids:
            raise ValueError('duplicate source or correlated family; select one representative')
        families.add(o.family); ids.add(o.source_id)
        if o.image_sha256 != image_sha256 or o.projection_validated is not True:
            raise ValueError('source image mismatch or projection not attested')
        if o.intrinsics.shape != (3,3) or o.intrinsics.dtype != K.dtype or o.intrinsics.device != K.device or not torch.equal(o.intrinsics,K):
            raise ValueError('source camera mismatch; align native grid first')
        if any(t.shape != reference.shape or t.dtype != reference.dtype or t.device != reference.device for t in (o.depth,o.support)):
            raise ValueError('unaligned source arrays')
        if not bool((torch.isfinite(o.support)&(o.support>=0)&(o.support<=1)).all()):
            raise ValueError('invalid support')
    valid_ref=torch.isfinite(reference)&(reference>0)
    log_ref=torch.where(valid_ref,reference,1.).log()
    sum_w=torch.zeros_like(reference); sum_delta=torch.zeros_like(reference)
    lo=torch.full_like(reference,float('inf')); hi=torch.full_like(reference,-float('inf'))
    count=torch.zeros_like(reference,dtype=torch.uint8); bits=count.clone()
    rejected=torch.zeros_like(reference,dtype=torch.bool)
    safe_x=torch.ones_like(reference[:,:-1],dtype=torch.bool)
    safe_y=torch.ones_like(reference[:-1],dtype=torch.bool)
    reports=[]; bands=[]
    for i,o in enumerate(sorted(observations,key=lambda x:x.source_id)):
        # Original local gate and global robust tile-scale check; no new solver.
        agreement=depth_agreement(reference,o.depth,o.support)
        entry=dict(source_id=o.source_id,family=o.family,revision=o.revision,bit=1<<i,agreement=agreement)
        reports.append(entry)
        if not agreement['accepted']:
            continue
        w,report=depth_admission(reference,o.depth,o.support,agreement['log_scale'])
        entry['local_admission']=report
        observed=valid_ref&torch.isfinite(o.depth)&(o.depth>0)&(o.support>.8)
        admitted=(w>0)&observed
        rejected |= observed&~admitted
        delta=torch.where(admitted,torch.where(observed,o.depth,1.).log()+agreement['log_scale']-log_ref,0.)
        weight=torch.where(admitted,w*o.support,0.)
        native_log=torch.where(observed,o.depth,1.).log()
        # Do not let averaging conceal a discontinuity in a contributing map.
        safe_x &= ~(admitted[:,:-1]&admitted[:,1:]&((native_log[:,1:]-native_log[:,:-1]).abs()>=.08))
        safe_y &= ~(admitted[:-1]&admitted[1:]&((native_log[1:]-native_log[:-1]).abs()>=.08))
        if anatomical:bands.append((o.family,delta,weight))
        sum_delta += weight*delta; sum_w += weight
        lo=torch.where(admitted,torch.minimum(lo,delta),lo)
        hi=torch.where(admitted,torch.maximum(hi,delta),hi)
        count += admitted.to(torch.uint8); bits |= admitted.to(torch.uint8)*(1<<i)
    spread=torch.where(count>=2,hi-lo,float('nan'))
    conflict=(count>=2)&(spread>conflict_log)
    blocked=(count>0)&rejected
    admitted=(count>0)&~conflict&~blocked
    # Mean rather than sum: agreeing models do not increase maximum strength.
    weight=torch.where(admitted,sum_w/count.clamp_min(1),0.)
    delta=torch.where(admitted,sum_delta/sum_w.clamp_min(torch.finfo(reference.dtype).tiny),0.)
    # User-observed anatomical advantage is an experimental weighting policy,
    # not a measured ranking. Smooth ONLY the aligned residual, never Z itself.
    # Detect conflicts using the raw observations BEFORE band weighting.
    policy=None
    if anatomical and any(f=='sapiens2' for f,_,_ in bands):
        from multiband_fusion import _sum_edges,_degree
        ex=safe_x&admitted[:,:-1]&admitted[:,1:]&(bits[:,:-1]==bits[:,1:])
        ey=safe_y&admitted[:-1]&admitted[1:]&(bits[:-1]==bits[1:])
        # Also cut at reference jumps; no extrapolation into absent sources.
        ex &= (log_ref[:,1:]-log_ref[:,:-1]).abs()<.08
        ey &= (log_ref[1:]-log_ref[:-1]).abs()<.08
        low_sum=torch.zeros_like(reference);low_weight=low_sum.clone();fine_sum=low_sum.clone();fine_weight=low_sum.clone()
        for family,r,w in bands:
            w=torch.where(admitted,w,0.)
            wx=ex*torch.minimum(w[:,:-1],w[:,1:]);wy=ey*torch.minimum(w[:-1],w[1:]);degree=_degree(wx,wy)
            low=torch.where(w>0,r,0.)
            for _ in range(64):low=low+.20*(_sum_edges(low,wx,wy)-degree*low)
            # SAPIENS governs coarse anatomy only; other heads retain detail.
            coarse_gain,fine_gain=(2.,.15) if family=='sapiens2' else (1.,1.)
            low_sum+=coarse_gain*w*low;low_weight+=coarse_gain*w
            fine_sum+=fine_gain*w*(r-low);fine_weight+=w
        tiny=torch.finfo(reference.dtype).tiny
        delta=torch.where(admitted,(low_sum/low_weight.clamp_min(tiny)+fine_sum/fine_weight.clamp_min(tiny)).clamp(-.20,.20),0.)
        policy=dict(name='anatomy_coarse_priority_v1',diffusion_steps=64,sapiens_coarse_weight=2.,sapiens_fine_gain=.15,
                    role='experimental residual-band weighting, no confidence or metric accuracy claim')
    target=torch.where(admitted,reference*delta.exp(),reference)
    good=torch.isfinite(target)&(target>0)
    admitted &= good
    weight=torch.where(admitted,weight,0.); target=torch.where(admitted,target,reference)
    # Cut the regularization graph at changes in participating source set.
    # The existing solver also cuts reference and target depth discontinuities.
    edge_x=safe_x&admitted[:,:-1]&admitted[:,1:]&(bits[:,:-1]==bits[:,1:])
    edge_y=safe_y&admitted[:-1]&admitted[1:]&(bits[:-1]==bits[1:])
    report=dict(method='aligned_multisource_evidence_v1',image_sha256=image_sha256,
                sources=reports,metric_validated=False,requires_independent_validation=True,
                admitted=int(admitted.sum()),conflict=int(conflict.sum()),
                blocked_by_local_rejection=int(blocked.sum()),conflict_log=conflict_log,
                weight_semantics='heuristic_mean_not_probability',anatomical_policy=policy)
    return dict(target=target,weight=weight,source_count=count,source_bits=bits,
                conflict=conflict,local_rejection=blocked,spread_log=spread,
                edge_x=edge_x,edge_y=edge_y,report=report)


@torch.no_grad()
def collect_normals(reference,K,image_sha256,evidence,observation):
    """One external normal head per numerical proposal; never a depth vote.

    Corroboration uses the reference or admitted depth anchor. Agreement is
    heuristic; the anchor is not an independent sensor. Orient only the
    solver's plane constraints towards the camera, not exported surface IDs.
    """
    o=observation
    if not isinstance(o,NormalObservation) or any(not isinstance(s,str) or not s.strip() for s in (o.source_id,o.family,o.revision)):
        raise ValueError('invalid normal provenance')
    if o.image_sha256!=image_sha256 or o.projection_validated is not True:
        raise ValueError('normal image mismatch or projection not attested')
    if o.intrinsics.dtype!=K.dtype or o.intrinsics.device!=K.device or not torch.equal(o.intrinsics,K):
        raise ValueError('normal camera mismatch')
    n=o.normals;a=o.support
    if n.shape!=(*reference.shape,3) or a.shape!=reference.shape or any(t.dtype!=reference.dtype or t.device!=reference.device for t in (n,a)):
        raise ValueError('unaligned normal arrays')
    if not bool((torch.isfinite(a)&(a>=0)&(a<=1)).all()):raise ValueError('invalid normal support')
    mask,report=normal_admission(reference,evidence['target'],a,n,K,evidence['weight'])
    length=n.norm(dim=-1)
    n=torch.where(mask[...,None],n/length.clamp_min(1e-8)[...,None],0.)
    # Pinhole ray for integer-center pixels, including skew.
    yy=(torch.arange(reference.shape[0],device=K.device,dtype=K.dtype)[:,None]-K[1,2])/K[1,1]
    xx=(torch.arange(reference.shape[1],device=K.device,dtype=K.dtype)[None,:]-K[0,2]-K[0,1]*yy)/K[0,0]
    dot=n[...,0]*xx+n[...,1]*yy+n[...,2]
    mask &= torch.isfinite(dot)&(dot.abs()>.1)
    n=torch.where(mask[...,None],torch.where((dot>0)[...,None],-n,n),float('nan'))
    report.update(source_id=o.source_id,family=o.family,revision=o.revision,
                  solver_admitted=int(mask.sum()),orientation='camera_facing_plane_constraint_only',
                  independence_claim=False)
    return n,mask,report


@torch.no_grad()
def propose(reference,K,image_sha256,observations,*,normal=None,preset='balanced',conflict_log=.08):
    """Explicit numerical candidate only: no Gaussian transport/publication."""
    from robust_fusion import solve
    from fusion_presets import resolve
    e=collect(reference,K,image_sha256,observations,conflict_log=conflict_log)
    if e['report']['admitted']<128:
        return reference.clone(),e,dict(guidance_applied=False,reason='insufficient_local_support',requires_independent_validation=True)
    normals=None
    if normal is not None:
        normals,mask,normal_report=collect_normals(reference,K,image_sha256,e,normal)
        e['normal_admitted']=mask;e['report']['normal']=normal_report
    # Alpha has already been applied per source. Do not apply twice.
    out,report=solve(reference,e['target'],torch.ones_like(reference),K,e['weight'],0.,resolve(preset)['settings'],normals=normals,edge_mask=(e['edge_x'],e['edge_y']))
    return out,e,report

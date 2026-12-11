"""Subject-only Sapiens-first screened normal integration, diagnostic candidate.

Reuse existing relative-depth band, normal admission, and matrix-free robust
solver. RGB never enters geometry. All lengths are relative, not metric truth.
"""
import torch
from anatomy_detail import propose, subject_scale, _normal_gate
from local_admission import depth_admission, normal_admission
from multiband_fusion import _degree
from robust_fusion import solve
from fusion_presets import resolve


def _halo(mask):
    out=mask.clone()
    out[:,1:] |= mask[:,:-1]; out[:,:-1] |= mask[:,1:]
    out[1:] |= mask[:-1]; out[:-1] |= mask[1:]
    return out


@torch.no_grad()
def integrate(dp2,human,alpha,K,normals,*,relief_fraction=.003,jump=.08):
    """Return baseline, DP2 band candidate and screened geometry with audit.

    Use a shared confident subject core. DP2 band remains an anchor, never a
    replacement. No candidate survives if affected valid-normal stencils regress
    beyond the existing local tolerance. Unknown stencils are protected.
    """
    if not 0<relief_fraction<=.01: raise ValueError('invalid relief fraction')
    if normals.shape!=(*human.shape,3) or normals.dtype!=human.dtype or normals.device!=human.device:
        raise ValueError('aligned normals required')
    if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
    a=torch.where(alpha>=.99,alpha,0.)
    maps,prior=propose(dp2,human,a,K,mode='subject_relative',relief_fraction=relief_fraction,jump=jump)
    base,band=maps['sapiens'],maps['hybrid']
    subject=torch.isfinite(base)&(base>0)&(a>=.99)
    report=dict(method='sapiens_first_screened_normals_v1',prior=prior,metric_validated=False,
                independent_view_validated=False,geometry_published=False,subject_only=True,
                status='sapiens_only',reason='prior_rejected',changed_pixels=0)
    def result(z):return dict(sapiens=base,dp2_band=band,hybrid=z,admitted=subject&(z!=base)),report
    if not prior['relative_scale_applied'] or prior['status']=='sapiens_only_filter_rejected':return result(base.clone())
    angle,length,_=subject_scale(subject,base,K)
    cap=length*relief_fraction
    w,local=depth_admission(dp2,human,a,prior['cross_source']['log_scale'],jump=jump,screening_lengths=prior['screening_lengths_px'])
    valid=subject&(w>0)&torch.isfinite(dp2)&(dp2>0)
    b=torch.where(valid,base,1.).log();d=torch.where(valid,dp2,1.).log()
    def edges(x,y):
        return valid[x]&valid[y]&((b[x]-b[y]).abs()<jump)&((d[x]-d[y]).abs()<jump)
    ex=edges((slice(None),slice(None,-1)),(slice(None),slice(1,None)))
    ey=edges((slice(None,-1),slice(None)),(slice(1,None),slice(None)))
    core=valid&(_degree(ex.to(b.dtype),ey.to(b.dtype))==4)
    admitted,nr=normal_admission(base,band,a,normals,K,w,angle_deg=30.,jump=jump)
    active=core&admitted
    report.update(local_admission=local,normal_admission=nr,active_pixels=int(active.sum()),
                  subject_span=angle,relative_length=length,max_axial_displacement_relative_units=cap)
    if not bool(active.any()):report['reason']='no_corroborated_normals';return result(base.clone())
    # Align signs consistently toward the source camera; plane ratios are sign invariant.
    yy=(torch.arange(base.shape[0],device=b.device,dtype=b.dtype)[:,None]-K[1,2])/K[1,1]
    xx=(torch.arange(base.shape[1],device=b.device,dtype=b.dtype)[None,:]-K[0,2])/K[0,0]
    dot=normals[...,0]*xx+normals[...,1]*yy+normals[...,2]
    n=torch.where(active[...,None],torch.where((dot>0)[...,None],-normals,normals),float('nan'))
    settings={**resolve('preserve-detail')['settings'],'structure_strength':1.,
              'smooth_angle':min(.15,angle*.005),'normal_angle':min(.35,angle*.08),
              'max_log_correction':.015}
    trial,sr=solve(base,band,a,K,torch.where(active,w,0.),0.,settings,normals=n,edge_mask=(ex,ey))
    report.update(solver=sr,settings=settings)
    if not sr['guidance_applied']:report['reason']='solver_rejected';return result(base.clone())
    delta=torch.where(active,(trial-base).clamp(-cap,cap),0.)
    # Avoid numerical noise triggering a large stencil transaction. Relative threshold.
    delta=torch.where(delta.abs()>length*1e-7,delta,0.)
    initial=int((delta!=0).sum()); conflicts=0
    for i in range(9):
        candidate=base+delta
        good,comp,improved=_normal_gate(base,candidate,a,normals,K,valid,jump)
        affected=_halo(delta!=0)
        bad=affected&(~good|~comp)
        if i==0:conflicts=int(bad.sum())
        if not bool(bad.any()):break
        if i<8:delta=torch.where(_halo(bad),0.,delta)
    if bool(bad.any()) or not bool((improved&affected).any()):
        report.update(reason='normal_transaction_rejected_or_no_gain',initial_changed_pixels=initial,initial_conflicts=conflicts,remaining_conflicts=int(bad.sum()))
        return result(base.clone())
    z=base+delta
    if not bool((torch.isfinite(z[subject])&(z[subject]>0)).all()):raise ValueError('invalid solved surface')
    report.update(status='diagnostic_candidate',reason='normal_transaction_passed',changed_pixels=int((delta!=0).sum()),initial_changed_pixels=initial,
                  initial_conflicts=conflicts,remaining_conflicts=0,improved_stencils=int((improved&affected).sum()),max_abs_axial_displacement_relative_units=float(delta.abs().max()),pruning_passes=i)
    return result(z)

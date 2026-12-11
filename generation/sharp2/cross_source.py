"""Diagnostic-only depth agreement on an already aligned axial-Z grid.
No camera recovery, independent metric truth or calibrated uncertainty implied.
GPU tensor operations; a small tile summary is transferred for the JSON report.
"""
import math
import torch


@torch.no_grad()
def depth_agreement(reference, candidate, alpha, *, tiles=8, min_overlap=.75,
                    max_region_log_error=.12, max_pixel_p90=.20, max_scale_factor=10.):
    if reference.ndim != 2 or min(reference.shape)<2 or reference.dtype not in (torch.float32,torch.float64):
        raise ValueError('invalid reference depth')
    if any(t.shape!=reference.shape or t.device!=reference.device or t.dtype!=reference.dtype for t in (candidate,alpha)):
        raise ValueError('aligned depth/alpha tensors required')
    if type(tiles) is not int or not 1<=tiles<=16 or not all(math.isfinite(x) and 0<x<=1 for x in (min_overlap,max_region_log_error,max_pixel_p90)):
        raise ValueError('invalid diagnostic thresholds')
    if not math.isfinite(max_scale_factor) or max_scale_factor<1:raise ValueError('invalid scale bound')
    if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
    subject=alpha>.8
    valid=subject&torch.isfinite(reference)&(reference>0)&torch.isfinite(candidate)&(candidate>0)
    ratio=torch.where(valid,torch.where(valid,reference,1.).log()-torch.where(valid,candidate,1.).log(),float('nan'))
    h,w=reference.shape; rows=min(tiles,max(1,h//8));cols=min(tiles,max(1,w//8))
    stats=[]; bounds=[]
    for i in range(rows):
        for j in range(cols):
            y0,y1=i*h//rows,(i+1)*h//rows;x0,x1=j*w//cols,(j+1)*w//cols
            block=ratio[y0:y1,x0:x1]; sub=subject[y0:y1,x0:x1]; ok=valid[y0:y1,x0:x1]
            stats.append(torch.stack((sub.sum().to(reference.dtype),ok.sum().to(reference.dtype),block.nanmedian())))
            bounds.append([y0,x0,y1,x1])
    values=torch.stack(stats).cpu().tolist()
    regions=[]; eligible=[]; unknown=0; count=sum(int(v[1]) for v in values); subject_count=sum(int(v[0]) for v in values)
    for box,(n,k,offset) in zip(bounds,values):
        n,k=int(n),int(k)
        if n==0:continue
        usable=k>=16 and k>=min_overlap*n and math.isfinite(offset)
        if usable:eligible.append(offset)
        elif n>=16:unknown+=1
        regions.append(dict(box_yxyx=box,subject=n,overlap=k,log_scale=offset if math.isfinite(offset) else None,usable=usable))
    coverage=count/max(1,subject_count)
    report=dict(method='spatial_log_scale_agreement_v1',accepted=False,metric_validated=False,
                overlap=count,subject_pixels=subject_count,coverage=coverage,tiles_hw=[rows,cols],
                eligible_regions=len(eligible),unknown_regions=unknown,regions=regions,
                thresholds=dict(min_overlap=min_overlap,max_region_log_error=max_region_log_error,max_pixel_p90=max_pixel_p90,max_scale_factor=max_scale_factor),
                scale_semantics='candidate_to_reference_relative_only')
    if count<128 or len(eligible)<2 or coverage<min_overlap or unknown:
        return dict(report,reason='insufficient_spatial_support')
    # Equal weight per supported spatial tile, midpoint median, not a local warp.
    eligible.sort(); n=len(eligible); offset=(eligible[(n-1)//2]+eligible[n//2])/2
    for region in regions:
        region['residual_log_scale']=region['log_scale']-offset if region['usable'] else None
    max_region=max(abs(x-offset) for x in eligible)
    # Exact fraction of ALL overlapping pixels outside the residual bound.
    # The sampled quantile is for reporting only, never the admission gate.
    tail=float((valid&((ratio-offset).abs()>max_pixel_p90)).sum())/count
    # Bounded deterministic sample for pixel-tail diagnostic; regional medians use all pixels.
    stride=max(1,math.ceil(math.sqrt(h*w/65536)))
    sampled=ratio[::stride,::stride]; sampled=sampled[torch.isfinite(sampled)]
    p90=float(torch.quantile((sampled-offset).abs(),.90)) if sampled.numel()>=128 else None
    try: scale=math.exp(offset)
    except OverflowError: scale=float("inf")
    if not math.isfinite(scale) or scale<=0:return dict(report,reason='invalid_scale')
    accept=max_region<=max_region_log_error and tail<=.10 and abs(offset)<=math.log(max_scale_factor)
    reason='compatible_relative_prior' if accept else ('scale_outside_guard_bound' if abs(offset)>math.log(max_scale_factor) else 'spatial_depth_disagreement')
    return dict(report,accepted=accept,reason=reason,
                log_scale=offset,relative_scale=scale,max_region_log_error=max_region,p90_pixel_log_error=p90,
                pixel_sample_count=int(sampled.numel()),pixel_sample_stride=stride,exact_tail_fraction=tail)


def normal_stencil_comparison(depth, alpha, normals, K, y, x, jump, *, admitted=None):
    """Return external validity, comparable mask and signed dot on explicit stencils."""
    from surface_evidence import perspective_normal
    n=normals[y,x];length=n.norm(dim=-1)
    ext_ok=torch.isfinite(n).all(-1)&torch.isfinite(length)&((length-1).abs()<=.05)&(alpha[y,x]>.8)
    n=torch.where(ext_ok[:,None],n/length.clamp_min(1e-8)[:,None],0.)
    offsets=((0,0),(0,-1),(0,1),(-1,0),(1,0))
    subject=torch.stack([(alpha[y+dy,x+dx]>.8) if admitted is None else ((alpha[y+dy,x+dx]>.8)&admitted[y+dy,x+dx]) for dy,dx in offsets],-1).all(-1)
    z=torch.stack([depth[y+dy,x+dx] for dy,dx in offsets],-1)
    valid=torch.isfinite(z)&(z>0)
    log=torch.where(valid,z,1.).log();rel=log[:,:1]-log
    good=valid.all(-1)&(rel.abs().amax(-1)<=jump)&ext_ok&subject
    inv=torch.where(good[:,None],rel,0.).exp()
    du=(inv[:,2]-inv[:,1])*.5;dv=(inv[:,4]-inv[:,3])*.5
    geom,ok=perspective_normal(du,dv,inv[:,0],x.to(depth.dtype)-K[0,2],y.to(depth.dtype)-K[1,2],K)
    return ext_ok,good&ok,(geom*n).sum(-1).clamp(-1,1)


@torch.no_grad()
def normal_agreement(reference, candidate, alpha, normals, K, *, max_samples=65536, jump=.05):
    """Sparse orientation comparison, not truth or uncertainty calibration.
    Uses the existing perspective-normal formula. Relative inverse-Z avoids
    numerical dependence on a uniform metric scale. Exclude depth jumps.
    """
    if reference.ndim!=2 or min(reference.shape)<3 or reference.dtype not in (torch.float32,torch.float64):raise ValueError('invalid depth grid for normals')
    if any(t.device!=reference.device or t.dtype!=reference.dtype for t in (candidate,alpha,normals,K)) or candidate.shape!=reference.shape or alpha.shape!=reference.shape or normals.shape!=(*reference.shape,3):raise ValueError('aligned normal diagnostic tensors required')
    if K.shape!=(3,3) or not bool(torch.isfinite(K).all()) or not bool((K.diag()[:2]>0).all()) or not bool((K[2]==K.new_tensor([0,0,1])).all()) or K[1,0]!=0:raise ValueError('invalid camera')
    if type(max_samples) is not int or max_samples<128 or not math.isfinite(jump) or not 0<jump<=.25:raise ValueError('invalid normal sampling settings')
    if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
    h,w=reference.shape; stride=max(1,math.ceil(math.sqrt((h-2)*(w-2)/max_samples)))
    # Highly elongated grids need an additional stride bound.
    while math.ceil((h-2)/stride)*math.ceil((w-2)/stride)>max_samples:stride+=1
    yy,xx=torch.meshgrid(torch.arange(1,h-1,stride,device=reference.device),torch.arange(1,w-1,stride,device=reference.device),indexing='ij')
    y,x=yy.flatten(),xx.flatten()
    ext_ok,mask1,dot1=normal_stencil_comparison(reference,alpha,normals,K,y,x,jump)
    _,mask2,dot2=normal_stencil_comparison(candidate,alpha,normals,K,y,x,jump)
    def compare(mask,dot):
        dot=dot[mask];count=dot.numel()
        if count<128:return dict(comparable=count,median_axis_deg=None,p90_axis_deg=None,opposed_fraction=None)
        angle=dot.abs().acos()*180/math.pi
        med,p90=torch.quantile(angle,angle.new_tensor([.5,.9])).cpu().tolist()
        return dict(comparable=count,median_axis_deg=med,p90_axis_deg=p90,opposed_fraction=float((dot<0).float().mean()))
    return dict(method='sparse_perspective_stencil_v1',samples=int(x.numel()),stride=stride,normal_valid_samples=int(ext_ok.sum()),normal_jump=jump,reference=compare(mask1,dot1),candidate=compare(mask2,dot2),metric_validated=False)

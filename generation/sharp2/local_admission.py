"""Conservative local agreement of aligned priors, not a truth/confidence map.
Pixel gate precedes graph diffusion; rejected samples cannot seed the solver.
Context diffusion scales are native-grid pixels, not calibrated metric bands.
"""
import math
import torch
from multiband_fusion import _sum_edges, _degree


@torch.no_grad()
def depth_admission(reference, candidate, alpha, log_scale, *, soft=.08, hard=.20,
                    context_soft=.08, context_hard=.16, jump=.08, steps=(4,16), screening_lengths=None):
    if reference.ndim!=2 or min(reference.shape)<2 or reference.dtype not in (torch.float32,torch.float64):
        raise ValueError('invalid depth grid')
    if any(t.shape!=reference.shape or t.device!=reference.device or t.dtype!=reference.dtype for t in (candidate,alpha)):
        raise ValueError('aligned tensors required')
    if not math.isfinite(log_scale) or not 0<soft<hard<=1 or not 0<context_soft<context_hard<=1 or not 0<jump<=.25:
        raise ValueError('invalid local admission thresholds')
    if len(steps)!=2 or any(type(s) is not int for s in steps) or not 0<steps[0]<steps[1]<=64:
        raise ValueError('invalid context scales')
    if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
    valid=(alpha>.8)&torch.isfinite(reference)&(reference>0)&torch.isfinite(candidate)&(candidate>0)
    d=torch.where(valid,reference,1.).log();h=torch.where(valid,candidate,1.).log()
    error=(h+log_scale-d).abs()
    # The exact per-pixel gate cannot miss a tiny region or a single pixel.
    initial=valid&(error<hard)
    def edge(a,b):
        dj=(d[a]-d[b]).abs();hj=(h[a]-h[b]).abs()
        return (initial[a]&initial[b]&(dj<jump)&(hj<jump)).to(d.dtype)*torch.exp(-((dj/jump).square()+(hj/jump).square()))
    wx=edge((slice(None),slice(None,-1)),(slice(None),slice(1,None)))
    wy=edge((slice(None,-1),slice(None)),(slice(1,None),slice(None)))
    degree=_degree(wx,wy)
    field=torch.where(initial,error,0.); context=torch.zeros_like(field)
    solves=[]
    if screening_lengths is None:
        for i in range(1,steps[-1]+1):
            field=field+.20*(_sum_edges(field,wx,wy)-degree*field)
            if i in steps:context=torch.maximum(context,field)
    else:
        from multiband_fusion import screened_lowpass
        for sx,sy in screening_lengths:
            sm,info=screened_lowpass(field,wx,wy,sx,sy);solves.append(info)
            if not info['converged'] or not bool(torch.isfinite(sm).all()):
                return torch.zeros_like(field),dict(method='local_log_depth_graph_gate_v2',reason='context_solver_rejected',valid_overlap=int(valid.sum()),admitted=0,context_solves=solves,metric_validated=False)
            context=torch.maximum(context,sm)
    def taper(x,a,b):
        t=((b-x)/(b-a)).clamp(0,1)
        return t*t*(3-2*t)
    weight=torch.where(initial,torch.minimum(taper(error,soft,hard),taper(context,context_soft,context_hard)),0.)
    rejected=valid&(weight==0); count=int(valid.sum()); admitted=int((weight>0).sum())
    return weight,dict(method='local_log_depth_graph_gate_v1',valid_overlap=count,admitted=admitted,
        rejected=int(rejected.sum()),pixel_hard_rejected=int((valid&~initial).sum()),
        context_rejected=int((initial&rejected).sum()),attenuated=int(((weight>0)&(weight<1)).sum()),
        mean_weight=float(weight.sum())/max(count,1),thresholds=dict(soft=soft,hard=hard,context_soft=context_soft,context_hard=context_hard,jump=jump),
        context_steps=list(steps) if screening_lengths is None else None,context_units='native_pixels_diffusion_iterations' if screening_lengths is None else 'screened_pixel_lengths_from_subject_angle',context_screening_lengths=screening_lengths,context_solves=solves,metric_validated=False)


@torch.no_grad()
def normal_admission(reference,candidate,alpha,normals,K,weight,*,angle_deg=45.,jump=.05,batch=65536):
    """Dense corroboration on a bounded stencil batch; unknown != disagreement.
    A normal may constrain the solver only if at least one depth corroborates it.
    Sign is immaterial for the plane-ratio constraint. No uncertainty calibration.
    """
    from cross_source import normal_stencil_comparison
    if reference.ndim!=2 or reference.dtype not in (torch.float32,torch.float64) or any(t.shape!=reference.shape for t in (candidate,alpha,weight)) or normals.shape!=(*reference.shape,3):raise ValueError('invalid normal grid')
    if any(t.device!=reference.device or t.dtype!=reference.dtype for t in (candidate,alpha,normals,K,weight)):raise ValueError('incompatible normal tensors')
    if K.shape!=(3,3) or not bool(torch.isfinite(K).all()) or not bool((K.diag()[:2]>0).all()) or not bool((K[2]==K.new_tensor([0,0,1])).all()) or K[1,0]!=0:raise ValueError('invalid camera')
    if not 0<angle_deg<90 or not 0<jump<=.25 or type(batch) is not int or batch<1:raise ValueError('invalid normal admission settings')
    supported=weight>0
    h,w=reference.shape; admitted=torch.zeros_like(reference,dtype=torch.bool); comparable=admitted.clone()
    if min(h,w)>=3:
        # Bounded batches; no full HxWx3 derived normal buffers.
        for start in range(0,(h-2)*(w-2),batch):
            idx=torch.arange(start,min(start+batch,(h-2)*(w-2)),device=reference.device)
            y=idx//(w-2)+1;x=idx%(w-2)+1
            _,c1,d1=normal_stencil_comparison(reference,alpha,normals,K,y,x,jump,admitted=supported)
            _,c2,d2=normal_stencil_comparison(candidate,alpha,normals,K,y,x,jump,admitted=supported)
            a1=c1&(d1.abs()>=math.cos(math.radians(angle_deg)));a2=c2&(d2.abs()>=math.cos(math.radians(angle_deg)))
            comparable[y,x]=c1|c2;admitted[y,x]=a1|a2
    count=int(admitted.sum()); comp=int(comparable.sum()); valid_n=int((torch.isfinite(normals).all(-1)&(weight>0)).sum())
    return admitted,dict(method='dense_local_normal_corroboration_v1',admitted=count,comparable=comp,
                         contradictory=comp-count,unverified=max(0,valid_n-comp),angle_deg=angle_deg,metric_validated=False)

"""Bounded graph multiband fusion of aligned axial depth and optional normals.

No interpolation across rejected graph edges. Human scale is relative only.
This is a candidate prior, not an independent metric/photographic validation.
"""
import math
import torch
import torch.nn.functional as F


def _sum_edges(x, wx, wy):
    return (F.pad(wx*x[:,1:],(0,1))+F.pad(wx*x[:,:-1],(1,0))+
            F.pad(wy*x[1:],(0,0,0,1))+F.pad(wy*x[:-1],(0,0,1,0)))


def _degree(wx,wy):
    return F.pad(wx,(0,1))+F.pad(wx,(1,0))+F.pad(wy,(0,0,0,1))+F.pad(wy,(0,0,1,0))


@torch.no_grad()
def screened_lowpass(field, wx, wy, sigma_x, sigma_y, *, iterations=256, tolerance=1e-4):
    """Solve (I + L_sigma) x = field on the existing cut graph.

    Sigma is a screening length in pixels, not a Gaussian standard deviation.
    Caller converts its angular/subject scale to pixel lengths per axis.
    No coarse resampling or crossing of rejected graph edges.
    """
    from robust_fusion import _pcg
    if not all(math.isfinite(v) and 0<v<=256 for v in (sigma_x,sigma_y)):
        raise ValueError('screening length outside supported pixel budget')
    return _pcg(field,wx*sigma_x**2,wy*sigma_y**2,field.clone(),iterations,tolerance)


@torch.no_grad()
def fuse_multiband(depth,human,alpha,K,*,normals=None,strength=.65,steps=(4,16,64),jump=.08,log_scale=None,admission=None):
    """All dense operations on input device; only final scalar report synchronizes.

    Diffusion scales are in pixel units. Normal constraints operate on edge
    differences of log axial Z, with a bounded anchored correction.
    """
    if depth.ndim!=2 or min(depth.shape)<2 or depth.dtype not in (torch.float32,torch.float64):raise ValueError('invalid depth')
    if any(t.shape!=depth.shape or t.device!=depth.device or t.dtype!=depth.dtype for t in (human,alpha)):raise ValueError('aligned guidance required')
    if K.shape!=(3,3) or K.device!=depth.device or K.dtype!=depth.dtype or not bool(torch.isfinite(K).all()) or not bool((K.diag()[:2]>0).all()) or not bool((K[2]==K.new_tensor([0,0,1])).all()) or K[1,0]!=0:raise ValueError('invalid camera')
    if not 0<=strength<=1 or not 0<jump<=.25 or len(steps)!=3 or any(type(s) is not int for s in steps) or not 0<steps[0]<steps[1]<steps[2]<=256:raise ValueError('invalid fusion settings')
    if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
    valid=torch.isfinite(depth)&(depth>0)&torch.isfinite(human)&(human>0)&(alpha>.8)
    if admission is not None:
        if admission.shape!=depth.shape or admission.device!=depth.device or admission.dtype!=depth.dtype or not bool((torch.isfinite(admission)&(admission>=0)&(admission<=1)).all()):raise ValueError('invalid local admission')
        if log_scale is None:raise ValueError('local admission requires independently estimated global scale')
        valid=valid&(admission>0)
    if int(valid.sum())<128:raise ValueError('insufficient overlapping human depth')
    d=torch.where(valid,depth,1.).log();h=torch.where(valid,human,1.).log()
    if log_scale is not None and not math.isfinite(log_scale):raise ValueError("invalid explicit log scale")
    offset=(d-h)[valid].median() if log_scale is None else d.new_tensor(log_scale)
    r=torch.where(valid,h+offset-d,0.)
    # Fixed local edge graph, including both estimators; no long-range taps.
    def weights(a,b):
        dj=(d[a]-d[b]).abs();hj=(h[a]-h[b]).abs()
        edge=(valid[a]&valid[b]&(dj<jump)&(hj<jump)).to(d.dtype)*torch.exp(-((dj/jump).square()+(hj/jump).square()))
        return edge if admission is None else edge*torch.minimum(admission[a],admission[b])
    left,right=(slice(None),slice(None,-1)),(slice(None),slice(1,None))
    top,bottom=(slice(None,-1),slice(None)),(slice(1,None),slice(None))
    wx,wy=weights(left,right),weights(top,bottom);degree=_degree(wx,wy)
    x=r;levels=[]
    for i in range(1,steps[-1]+1):
        # Symmetric explicit diffusion, step <= 1/4 of max degree (4).
        x=x+.20*(_sum_edges(x,wx,wy)-degree*x)
        if i in steps:levels.append(x)
    fine,mid,coarse=levels
    correction=.85*coarse+.35*(mid-coarse)+.10*(fine-mid)
    # No correction to unsupported singleton pixels. Soft taper near graph cuts.
    support=(degree/4).clamp(0,1)*alpha*valid
    if admission is not None:support=support*admission
    delta=(strength*support*correction).clamp(-.20,.20)
    normal_delta=torch.zeros_like(delta);edge_count=0
    if normals is not None:
        if normals.shape!=(*depth.shape,3) or normals.device!=depth.device or normals.dtype!=depth.dtype:raise ValueError('invalid aligned normals')
        length=normals.norm(dim=-1);ok=torch.isfinite(normals).all(-1)&(length>1e-6)&torch.isfinite(length)&valid
        n=torch.where(ok[...,None],normals/length.clamp_min(1e-6)[...,None],0.)
        yy=(torch.arange(depth.shape[0],device=d.device,dtype=d.dtype)[:,None]-K[1,2])/K[1,1]
        xx=(torch.arange(depth.shape[1],device=d.device,dtype=d.dtype)[None,:]-K[0,2]-K[0,1]*yy)/K[0,0]
        rays=torch.stack((xx,yy.expand_as(xx),torch.ones_like(xx)),-1)
        base=d+delta
        def targets(a,b,w):
            # For a plane n, Z_b/Z_a=(n.r_a)/(n.r_b).
            na,nb=n[a],n[b];ra,rb=rays[a],rays[b]
            aa=(na*ra).sum(-1);ab=(na*rb).sum(-1);ba=(nb*ra).sum(-1);bb=(nb*rb).sum(-1)
            ga=aa.abs().clamp_min(.1).log()-ab.abs().clamp_min(.1).log();gb=ba.abs().clamp_min(.1).log()-bb.abs().clamp_min(.1).log()
            target=.5*(ga+gb)-(base[b]-base[a])
            good=ok[a]&ok[b]&(aa*ab>0)&(ba*bb>0)&(torch.minimum(torch.minimum(aa.abs(),ab.abs()),torch.minimum(ba.abs(),bb.abs()))>.1)&((na*nb).sum(-1).abs()>.9)&((ga-gb).abs()<.02)&(target.abs()<.04)
            w=w*good
            return w,target.clamp(-.02,.02)*w
        nx,tx=targets(left,right,wx);ny,ty=targets(top,bottom,wy)
        # Minimize anchor ||e||² + weighted ||e_b-e_a-target||².
        forcing=F.pad(tx,(1,0))-F.pad(tx,(0,1))+F.pad(ty,(0,0,1,0))-F.pad(ty,(0,0,0,1))
        nd=_degree(nx,ny)
        for _ in range(16):normal_delta=(_sum_edges(normal_delta,nx,ny)+forcing)/(2+nd)
        normal_delta=(normal_delta*strength*support).clamp(-.02,.02)
        edge_count=int((nx>0).sum()+(ny>0).sum())
    total=(delta+normal_delta).clamp(-.20,.20)
    result=torch.where(valid,depth*total.exp(),depth)
    if not bool((torch.isfinite(result[valid])&(result[valid]>0)).all()):raise ValueError('nonfinite fusion result')
    return result,dict(fusion='graph_multiband_v1',overlap=int(valid.sum()),relative_scale=float(offset.exp()),diffusion_steps=list(steps),normal_edges=edge_count,max_log_correction=float(total.abs().max()),max_normal_log_correction=float(normal_delta.abs().max()),device=str(depth.device),requires_independent_validation=True)

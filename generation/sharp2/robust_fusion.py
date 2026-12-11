"""Experimental screened log-Z correction on a fixed admitted graph.
Matrix-free graph multigrid or Jacobi-preconditioned CG, Huber IRLS on normal edge residuals.
Angular scales (small-angle approximation), not metric bands or BiNI.
Nonconvergence returns the original depth.
"""
import math
import torch
import torch.nn.functional as F
from multiband_fusion import _degree


def _div(x,y):
    return F.pad(x,(1,0))-F.pad(x,(0,1))+F.pad(y,(0,0,1,0))-F.pad(y,(0,0,0,1))


def _pcg(rhs,wx,wy,x,iterations,tolerance,preconditioner="multigrid"):
    diag=1+_degree(wx,wy)
    def apply(v):return v+_div(wx*(v[:,1:]-v[:,:-1]),wy*(v[1:]-v[:-1]))
    if preconditioner=='multigrid':
        from graph_multigrid import Level
        mg=Level(torch.ones_like(rhs),wx,wy)
        pre=mg.cycle;levels=mg.levels
    elif preconditioner=='jacobi':
        pre=lambda r:r/diag;levels=1
    else:raise ValueError('unknown preconditioner')
    info=dict(preconditioner=preconditioner,levels=levels)
    r=rhs-apply(x);initial=float(rhs.norm());tol=max(initial*tolerance,1e-10)
    z=pre(r);p=z.clone();rz=(r*z).sum()
    count=0
    for count in range(iterations+1):
        norm=float(r.norm())
        if not math.isfinite(norm):break
        if norm<=tol:
            r=rhs-apply(x);norm=float(r.norm())
            if norm<=tol:return x,dict(converged=True,iterations=count,residual=norm,rhs_norm=initial,**info)
            z=pre(r);p=z.clone();rz=(r*z).sum()
        if count==iterations:break
        ap=apply(p);den=(p*ap).sum()
        if not bool(torch.isfinite(den)&(den>0)&torch.isfinite(rz)&(rz>0)):break
        step=rz/den;x=x+step*p;r=r-step*ap
        z=pre(r);new=(r*z).sum();p=z+(new/rz)*p;rz=new
    residual=float((rhs-apply(x)).norm())
    return x,dict(converged=False,iterations=count,residual=residual if math.isfinite(residual) else None,rhs_norm=initial if math.isfinite(initial) else None,**info)


@torch.no_grad()
def solve(depth,human,alpha,K,admission,log_scale,settings,*,normals=None,edge_mask=None,edge_weight=None,anchor_weight=None):
    if depth.ndim!=2 or min(depth.shape)<2 or depth.dtype not in (torch.float32,torch.float64):raise ValueError('invalid depth')
    if any(v.shape!=depth.shape or v.dtype!=depth.dtype or v.device!=depth.device for v in (human,alpha,admission)):raise ValueError('unaligned source')
    if K.shape!=(3,3) or K.dtype!=depth.dtype or K.device!=depth.device or not bool(torch.isfinite(K).all()&(K.diag()[:2]>0).all()&(K[2]==K.new_tensor([0,0,1])).all()&(K[1,0]==0)):raise ValueError('invalid camera')
    if not math.isfinite(log_scale) or not bool((torch.isfinite(admission)&(admission>=0)&(admission<=1)&torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid admission or scale')
    valid=torch.isfinite(depth)&(depth>0)&torch.isfinite(human)&(human>0)&(alpha>.8)&(admission>0)
    d=torch.where(valid,depth,1.).log();h=torch.where(valid,human,1.).log();weight=torch.where(valid,admission*alpha,0.)
    if anchor_weight is not None:
        if anchor_weight.shape!=depth.shape or anchor_weight.device!=depth.device or anchor_weight.dtype!=depth.dtype or not bool((torch.isfinite(anchor_weight)&(anchor_weight>=0)&(anchor_weight<=1)).all()):raise ValueError('invalid anchor weight')
    rhs0=weight*settings['structure_strength']*(h+log_scale-d)
    if anchor_weight is not None:rhs0=rhs0*anchor_weight
    def edges(a,b):
        dd=(d[a]-d[b]).abs();hh=(h[a]-h[b]).abs()
        return (valid[a]&valid[b]&(dd<.08)&(hh<.08))*torch.minimum(weight[a],weight[b])
    l,r=(slice(None),slice(None,-1)),(slice(None),slice(1,None))
    t,b=(slice(None,-1),slice(None)),(slice(1,None),slice(None))
    ex,ey=edges(l,r),edges(t,b)
    if edge_mask is not None:
        if not isinstance(edge_mask,(tuple,list)) or len(edge_mask)!=2 or any(not isinstance(m,torch.Tensor) or m.shape!=e.shape or m.device!=depth.device or m.dtype!=torch.bool for m,e in zip(edge_mask,(ex,ey))):
            raise ValueError('invalid graph edge mask')
        ex,ey=ex*edge_mask[0],ey*edge_mask[1]
    if edge_weight is not None:
        if not isinstance(edge_weight,(tuple,list)) or len(edge_weight)!=2 or any(not isinstance(m,torch.Tensor) or m.shape!=e.shape or m.device!=depth.device or m.dtype!=depth.dtype or not bool((torch.isfinite(m)&(m>=0)&(m<=1)).all()) for m,e in zip(edge_weight,(ex,ey))):
            raise ValueError('invalid graph edge weights')
        ex,ey=ex*edge_weight[0],ey*edge_weight[1]
    fx,fy=float(K[0,0]),float(K[1,1]);sx=ex*(fx*settings['smooth_angle'])**2;sy=ey*(fy*settings['smooth_angle'])**2
    nx,ny=torch.zeros_like(ex),torch.zeros_like(ey);tx,ty=nx,ny
    if normals is not None and settings['normal_angle']>0:
        if normals.shape!=(*depth.shape,3) or normals.device!=depth.device or normals.dtype!=depth.dtype:raise ValueError('unaligned normals')
        length=normals.norm(dim=-1);ok=valid&torch.isfinite(normals).all(-1)&torch.isfinite(length)&(length>1e-8)
        n=torch.where(ok[...,None],normals/length.clamp_min(1e-8)[...,None],0.)
        yy=(torch.arange(depth.shape[0],device=d.device,dtype=d.dtype)[:,None]-K[1,2])/K[1,1]
        xx=(torch.arange(depth.shape[1],device=d.device,dtype=d.dtype)[None,:]-K[0,2]-K[0,1]*yy)/K[0,0]
        rays=torch.stack((xx,yy.expand_as(xx),torch.ones_like(xx)),-1)
        def targets(a,b,e,f):
            na,nb=n[a],n[b];ra,rb=rays[a],rays[b]
            aa=(na*ra).sum(-1);ab=(na*rb).sum(-1);ba=(nb*ra).sum(-1);bb=(nb*rb).sum(-1)
            ga=aa.abs().clamp_min(.1).log()-ab.abs().clamp_min(.1).log();gb=ba.abs().clamp_min(.1).log()-bb.abs().clamp_min(.1).log()
            good=ok[a]&ok[b]&(aa*ab>0)&(ba*bb>0)&(torch.minimum(torch.minimum(aa.abs(),ab.abs()),torch.minimum(ba.abs(),bb.abs()))>.1)&((na*nb).sum(-1)>.9)&((ga-gb).abs()<.02)
            target=.5*(ga+gb)-(d[b]-d[a])
            return e*good*(f*settings['normal_angle'])**2,torch.where(good,target,0.)
        nx,tx=targets(l,r,ex,fx);ny,ty=targets(t,b,ey,fy)
    x=torch.zeros_like(d);reports=[]
    for i in range(settings['irls_steps']):
        def robust(w,error,f):return w*(settings['normal_huber']/f/error.abs().clamp_min(1e-12)).clamp_max(1.)
        wx=nx if i==0 else robust(nx,x[:,1:]-x[:,:-1]-tx,fx)
        wy=ny if i==0 else robust(ny,x[1:]-x[:-1]-ty,fy)
        rhs=rhs0+_div(wx*tx,wy*ty)
        x,report=_pcg(rhs,sx+wx,sy+wy,x,settings['iterations'],settings['tolerance'],settings.get('preconditioner','multigrid'));reports.append(report)
        if not report['converged']:break
    converged=all(r['converged'] for r in reports)
    bounded=x.clamp(-settings['max_log_correction'],settings['max_log_correction'])
    applied=converged and bool(torch.isfinite(bounded).all())
    result=torch.where(valid,depth*bounded.exp(),depth) if applied else depth.clone()
    if applied and not bool((torch.isfinite(result[valid])&(result[valid]>0)).all()):applied=False;result=depth.clone()
    return result,dict(fusion='screened_logz_guarded_v1',guidance_applied=applied,reason='accepted_numerical_candidate' if applied else 'solver_not_converged_or_invalid',pcg=reports,normal_edges=int((nx>0).sum()+(ny>0).sum()),max_log_correction=float(bounded.abs().max()) if applied else 0.,clipped_pixels=int((x.abs()>settings['max_log_correction']).sum()) if applied else 0,requires_independent_validation=True)

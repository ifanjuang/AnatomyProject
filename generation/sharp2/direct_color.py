"""Matrix-free bounded quadratic color fitting at fixed geometry and opacity.
For nonnegative compositing A, diag(A.T @ A @ 1) majorizes A.T @ A.
Use the existing differentiable raster for A and A.T, no dense pixel matrix.
This is a projected iterative solver, not a closed-form independent color fit.
"""
import math
import torch
from refine_surface import score, metrics, improves


def solve(render, initial, opacity, target, fg, bg, steps, *, color_regularization=.02, tolerance=1e-5, support=None):
    if not 1<=steps<=64 or not math.isfinite(color_regularization) or color_regularization<0 or not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError('invalid direct color settings')
    initial=initial.detach(); opacity=opacity.detach()
    if initial.ndim!=2 or initial.shape[1]!=3 or not len(initial) or not bool(torch.isfinite(initial).all()) or not bool(((initial>=0)&(initial<=1)).all()) or not bool(fg.any()):
        raise ValueError('invalid direct color input')
    with torch.no_grad():
        before,alpha=render(initial,opacity)
        baseline=metrics(score(before,alpha,target,fg,bg,torch)[1]);best=baseline.copy()
        if baseline['foreground_mean_alpha']<.01:raise RuntimeError('Insufficient initial foreground coverage; check camera')
        if support is None:
            black,_=render(torch.zeros_like(initial),opacity);white,_=render(torch.ones_like(initial),opacity)
            support=white-black
        if support.shape!=before.shape or not bool(torch.isfinite(support).all()) or bool((support< -1e-5).any()) or bool((support>1.00001).any()):raise RuntimeError('invalid linear compositing support')
        support=support.clamp(0,1)
    # Hessian row sums, including the identical ridge term used by Adam.
    with torch.enable_grad():
        probe=initial.clone().requires_grad_(True)
        rgb,_=render(probe,opacity)
        rows,=torch.autograd.grad(2*(rgb[fg]*support[fg]).mean(),probe)
    ridge=2*color_regularization/initial.numel()
    if not bool(torch.isfinite(rows).all()) or bool((rows< -1e-8).any()):raise RuntimeError('invalid color Hessian majorizer')
    observable=rows>0
    diag=rows.clamp_min(0)+ridge
    active=observable & (diag>0)
    denom=torch.where(active,diag,1.)
    def evaluate(c,gradient=False):
        with torch.set_grad_enabled(gradient):
            c=c.detach().requires_grad_(gradient); rgb,a=render(c,opacity)
            objective=(rgb[fg]-target[fg]).square().mean()+color_regularization*(c-initial).square().mean()
            if not bool(torch.isfinite(objective)) or not bool(torch.isfinite(rgb).all()) or not torch.allclose(a,alpha,atol=1e-6,rtol=1e-6):raise RuntimeError('nonfinite or non-fixed color raster')
            g=torch.autograd.grad(objective,c)[0].detach() if gradient else None
            if gradient and not bool(torch.isfinite(g).all()):raise RuntimeError('nonfinite color gradient')
            return float(objective.detach()),rgb.detach(),a.detach(),g
    x=initial.clone(); y=x; momentum=1.; objective,r,a,g=evaluate(x,True)
    initial_objective=objective; best_objective=objective; best_color=x.clone();best_rgb=r;best_alpha=a;best_step=0
    history=[];restart_count=0;converged=False;residual=None
    # Accelerated projected gradient in diagonal metric. An objective check
    # restarts momentum and halves the step if numerical assumptions fail.
    for i in range(steps):
        if i==0 or y is x:gy=g
        else:_,_,_,gy=evaluate(y,True)
        candidate=torch.where(active,(y-gy/denom).clamp(0,1),initial)
        value,cr,ca,cg=evaluate(candidate,True)
        if value>objective:
            restart_count+=1;momentum=1.;y=x
            gx=g
            candidate=x
            for shrink in (1.,.5,.25,.125):
                trial=torch.where(active,(x-shrink*gx/denom).clamp(0,1),initial)
                v,tr,ta,tg=evaluate(trial,True)
                if v<=objective:
                    candidate,value,cr,ca,cg=trial,v,tr,ta,tg;break
            else:break
        old=x;x=candidate;objective=value;g=cg
        m=metrics(score(cr,ca,target,fg,bg,torch)[1]);history.append(dict(step=i+1,regularized_objective=value,**m))
        if value<best_objective and improves(m,baseline,baseline):
            best_objective=value;best=m;best_color=x.clone();best_rgb=cr;best_alpha=ca;best_step=i+1
        # KKT residual in the preconditioned projected metric, evaluated at x.
        projected=torch.where(active,(x-g/denom).clamp(0,1),initial)
        residual=float((x-projected).abs().max())
        if residual<=tolerance:converged=True;break
        next_m=(1+math.sqrt(1+4*momentum*momentum))/2
        y=x if momentum==1. else torch.where(active,(x+(momentum-1)/next_m*(x-old)).clamp(0,1),initial)
        momentum=next_m
    # Report convergence for the actual published proposal, not an unreturned iterate.
    final_obj,_,_,final_grad=evaluate(best_color,True)
    residual=float((best_color-torch.where(active,(best_color-final_grad/denom).clamp(0,1),initial)).abs().max())
    return dict(baseline=baseline,best=best,best_step=best_step,best_stage='direct' if best_step else None,history=history,color=best_color,opacity=opacity,before=before.detach(),after=best_rgb,before_alpha=alpha.detach(),after_alpha=best_alpha,solver='matrix_free_projected_quadratic_v1',iterations=len(history),restarts=restart_count,regularized_objective_before=initial_objective,regularized_objective_after=final_obj,projected_residual=residual,converged=residual<=tolerance,unobservable_channels=int((~observable).sum()))

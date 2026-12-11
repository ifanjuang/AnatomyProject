"""Conservative candidate ordering and selected-row photometric proposals.
Neighborhood overlap is a proxy, never a proof of surface coverage.
"""
import numpy as np
import torch
from gpu_neighborhood import select_queries, neighborhood_evidence
from refine_surface import optimize

@torch.no_grad()
def rank(state,good,normals,scores,limit,device):
    def t(v):return torch.as_tensor(v,device=device)
    mass=t(scores['visible_mass']); residual=t(scores['weighted_residual']); eligible=t(good)&(t(scores['mean_residual'])>.005)
    queries=select_queries(torch.where(eligible,mass,0.),residual,limit=min(4096,4*limit))
    ns=t(normals).clone();ns[~t(good)]=float('nan')
    e=neighborhood_evidence(t(state['means']),t(state['scales']),t(state['quats']),queries,normal_sources={'depth':ns},weights=(t(state['opacities'])*mass/(mass+1.)))
    complete=e['neighborhood_complete'][queries];valid=queries[complete]
    # Dimensionless conditional and integrated residual ranks. Reserve both
    # signals; soft penalty only for nearby tangent-compatible weighted overlap.
    v=mass[valid];r=residual[valid];mean=r/v.clamp_min(1e-6)
    priority=.5*r/r.max().clamp_min(1e-8)+.5*mean/mean.max().clamp_min(1e-8) if len(valid) else r
    overlap=e['neighborhood_depth_tangent_weight'][valid]
    priority=priority/(1+.25*overlap)
    chosen=valid[torch.argsort(priority,descending=True,stable=True)[:limit]]
    return chosen.cpu().numpy(),dict(queried=len(queries),complete=int(complete.sum()),incomplete=int((~complete).sum()),selected=len(chosen),method='balanced_residual_tangent_overlap_v1')


def fit_rows(state,rows,render,target,fg,bg,steps,device,*,solver="adam",prepare_sparse=None):
    """Reuse existing optimizer, freeze all geometry and non-selected rows."""
    if solver not in ("adam","direct","cached"):raise ValueError("invalid color solver")
    rows=np.asarray(rows,dtype=np.int64)
    if rows.ndim!=1 or not len(rows) or len(np.unique(rows))!=len(rows) or np.any(rows<0) or np.any(rows>=len(state['ids'])) or not 1<=steps<=64:raise ValueError('invalid local fit selection')
    def t(x):return torch.as_tensor(x,device=device,dtype=torch.float32)
    idx=torch.as_tensor(rows,device=device);c=t(state['colors']);o=t(state['opacities'])
    def selected_render(c1,o1):return render(c.index_copy(0,idx,c1),o.index_copy(0,idx,o1))
    # Color only: exact alpha/geometry preservation. Opacity refinement is
    # intentionally postponed until real backend validation.
    with torch.no_grad():
        black,ba=selected_render(torch.zeros_like(c[idx]),o[idx]);white,wa=selected_render(torch.ones_like(c[idx]),o[idx])
        # Linear RGB: white minus black equals selected compositing weight.
        support=(white-black).mean(-1).clamp(0,1)*fg
        reg=.02*float(support[fg].square().mean())
    fallback=None
    if solver=="cached":
        from cached_color import solve_cached, CacheMismatch
        def factory(pixels):
            sparse=prepare_sparse(pixels)
            return lambda colors: sparse(c.index_copy(0,idx,colors))
        try:
            result=solve_cached(selected_render,c[idx],o[idx],target,fg,bg,black=black,white=white,black_alpha=ba,white_alpha=wa,color_regularization=reg,prepare_sparse=factory if prepare_sparse is not None else None)
        except CacheMismatch as exc:
            fallback=str(exc)
            from direct_color import solve
            result=solve(selected_render,c[idx],o[idx],target,fg,bg,steps,color_regularization=reg,support=white-black)
    elif solver=="direct":
        from direct_color import solve
        result=solve(selected_render,c[idx],o[idx],target,fg,bg,steps,color_regularization=reg,support=white-black)
    else:
        result=optimize(selected_render,c[idx],o[idx],target,fg,bg,'color',steps,torch,color_regularization=reg)
    def local_error(rgb):return float(((rgb-target).square().mean(-1)*support).sum()/support.sum().clamp_min(1e-8))
    before=local_error(result['before']);after=local_error(result['after'])
    return result['color'].cpu().numpy(),dict(solver=solver,cache_fallback=fallback,**{k:result[k] for k in ("iterations","restarts","regularized_objective_before","regularized_objective_after","projected_residual","converged","unobservable_channels","cache_mode","cache_pixels","cache_columns","cache_bytes","dense_calls","sparse_calls","sparse_unavailable_reason","dense_parity") if k in result},best_step=result['best_step'],baseline=result['baseline'],best=result['best'],support_weighted_mse_before=before,support_weighted_mse_after=after,support_relative_gain=(before-after)/max(before,1e-12),color_regularization=reg)

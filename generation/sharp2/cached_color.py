"""Small exact box-constrained color fit using frozen compositing columns.
Only 1..4 selected SH0 colors, black background, fixed geometry/opacity.
Cache is scoped to one proposal. Dense renderer remains final authority.
"""
from itertools import product
import numpy as np
import torch
from refine_surface import metrics, score, improves


class CacheMismatch(RuntimeError):
    """The linear cache does not reproduce the dense raster."""


def box_quadratic(H, b, initial, observable):
    """Minimize x^T H x - 2 b^T x independently for RGB, 0<=x<=1.
    Enumerate active sets (at most 81); solve tiny systems in CPU float64.
    Unobservable colors are frozen. Singular free systems use least squares.
    """
    H=np.asarray(H,dtype=np.float64); b=np.asarray(b,dtype=np.float64)
    initial=np.asarray(initial,dtype=np.float64); observable=np.asarray(observable,dtype=bool)
    n=len(initial)
    if n not in (1,2,3,4) or H.shape!=(n,n) or b.shape!=(n,3) or initial.shape!=(n,3) or observable.shape!=(n,) or not all(np.isfinite(v).all() for v in (H,b,initial)):
        raise ValueError('invalid cached color quadratic')
    out=initial.copy(); best=np.sum(out*(H@out)-2*b*out,axis=0)
    for status in product(*[(0,1,2) if v else (3,) for v in observable]):
        st=np.asarray(status); free=st==2; fixed=~free; x=initial.copy();x[st==0]=0.;x[st==1]=1.
        if free.any():
            mat=H[np.ix_(free,free)];rhs=b[free]-H[np.ix_(free,fixed)]@x[fixed]
            x[free]=np.linalg.lstsq(mat,rhs,rcond=1e-14)[0]
        ok=((x>=-1e-8)&(x<=1+1e-8)).all(0);x=np.clip(x,0,1)
        val=np.sum(x*(H@x)-2*b*x,axis=0);take=ok&(val<best)
        out[:,take]=x[:,take];best[take]=val[take]
    return out


def _close(a,b):
    return a.shape==b.shape and bool(torch.isfinite(a).all()) and bool(torch.isfinite(b).all()) and torch.allclose(a,b,atol=2e-6,rtol=2e-5)


@torch.no_grad()
def solve_cached(render, initial, opacity, target, fg, bg, *, black, white, black_alpha, white_alpha, color_regularization, prepare_sparse=None, max_cache_bytes=128*1024**2):
    n=len(initial)
    if n not in (1,2,3,4) or not bool(fg.any()):raise CacheMismatch('cached fit requires 1..4 colors and foreground')
    if not _close(black_alpha,white_alpha):raise CacheMismatch('alpha changes with color')
    support=white-black
    if not _close(support,support[...,:1].expand_as(support)) or not bool((support>=-2e-6).all()) or not bool((support<=1+2e-6).all()):raise CacheMismatch('nonlinear RGB support')
    # Full dense probes define support, including background pixels. No ROI
    # culling by center or approximate projected radius. Per-fit dense parity
    # catches cancellation and sparse API/ordering differences before use.
    region=(support!=0).any(-1);P=int(region.sum())
    # Budget accounts for coordinates and several local RGB temporaries as
    # well as the contribution columns (not the existing dense raster buffers).
    if P*(16+(n+16)*initial.element_size())>max_cache_bytes:raise CacheMismatch('local contribution cache budget exceeded')
    pixels=region.nonzero() if prepare_sparse is not None else None
    sparse=None; sparse_reason=None
    if prepare_sparse is not None and P:
        try:sparse=prepare_sparse(pixels)
        except (ValueError,TypeError) as exc:
            sparse_reason=str(exc)
    W=initial.new_empty((P,n));base=black[region];aa=black_alpha[region]
    sparse_calls=0;dense_basis_calls=0
    for start in range(0,n,3):
        col=torch.zeros_like(initial);k=min(3,n-start)
        idx=torch.arange(k,device=initial.device);col[start+idx,idx]=1
        if P:
            if sparse is None:
                rgb,a=render(col,opacity);rgb,a=rgb[region],a[region];dense_basis_calls+=1
            else:
                try:rgb,a=sparse(col);sparse_calls+=1
                except (ValueError,TypeError) as exc:raise CacheMismatch('sparse basis failed: '+str(exc)) from exc
                # Unexpected CUDA kernel failures propagate instead of masking
                # a potentially invalid CUDA context.
                a=a.reshape(-1)
            if rgb.shape!=(P,3) or not _close(a,aa):raise CacheMismatch('basis shape or alpha mismatch')
            W[:,start:start+k]=(rgb-base)[:,:k]
    if not bool(torch.isfinite(W).all()) or bool((W< -2e-6).any()) or not _close(W.sum(1),support[region].mean(-1)):
        raise CacheMismatch('contribution columns do not reproduce dense support')
    W=W.clamp_min(0)
    # Accumulate small Gram in bounded batches, avoiding an UHD x N matrix.
    local_fg=fg[region];N=int(fg.sum());G=initial.new_zeros((n,n),dtype=torch.float64);B=initial.new_zeros((n,3),dtype=torch.float64)
    desired=target[region]-base
    for start in range(0,P,65536):
        sel=local_fg[start:start+65536];a=W[start:start+65536][sel].double();y=desired[start:start+65536][sel].double()
        G+=a.T@a;B+=a.T@y
    G/=N;B/=N;obs=G.diag()>0;ridge=color_regularization/n
    H=G+ridge*torch.eye(n,device=G.device,dtype=G.dtype);b=B+ridge*initial.double()
    fit=box_quadratic(H.cpu().numpy(),b.cpu().numpy(),initial.cpu().numpy(),obs.cpu().numpy())
    candidate=torch.as_tensor(fit,device=initial.device,dtype=initial.dtype)
    before,alpha=render(initial,opacity);after,a=render(candidate,opacity)
    for col,dense,da in ((initial,before,alpha),(candidate,after,a)):
        prediction=black.clone();prediction[region]+=W@col
        if not _close(prediction,dense) or not _close(da,black_alpha):raise CacheMismatch('dense color parity failed')
    baseline=metrics(score(before,alpha,target,fg,bg,torch)[1]);best=metrics(score(after,a,target,fg,bg,torch)[1])
    if baseline['foreground_mean_alpha']<.01:raise RuntimeError('Insufficient initial foreground coverage; check camera')
    def obj(rgb,c):return float((rgb[fg]-target[fg]).square().mean()+color_regularization*(c-initial).square().mean())
    before_obj=obj(before,initial);after_obj=obj(after,candidate)
    accepted=after_obj<before_obj and improves(best,baseline,baseline)
    if not accepted:candidate=initial;after=before;a=alpha;best=baseline;after_obj=before_obj
    grad=H@candidate.double()-b;diag=H.diag().clamp_min(1e-30)[:,None]
    residual=float((candidate.double()-torch.where(obs[:,None],(candidate.double()-grad/diag).clamp(0,1),initial.double())).abs().max())
    return dict(projected_residual=residual,converged=residual<=1e-5,color=candidate,before=before,after=after,best_step=int(accepted),baseline=baseline,best=best,regularized_objective_before=before_obj,regularized_objective_after=after_obj,unobservable_channels=3*int((~obs).sum()),cache_mode='sparse' if sparse is not None else 'dense',cache_pixels=P,cache_columns=n,cache_bytes=P*n*initial.element_size(),dense_calls=4+dense_basis_calls,sparse_calls=sparse_calls,sparse_unavailable_reason=sparse_reason,dense_parity=True)

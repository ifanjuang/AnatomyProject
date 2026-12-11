"""Bounded local least-squares solver in a low-dimensional search subspace.
Caller owns parameterization, residual weights, geometry checks and commit.
"""
from dataclasses import dataclass
import math
from typing import Callable
import torch
from torch import Tensor

@dataclass(frozen=True)
class Result:
    x: Tensor
    accepted: bool
    reason: str
    loss_before: float
    loss_after: float
    predicted_reduction: float
    gain_ratio: float
    damping: float
    trials: int
    evaluations: int

@torch.no_grad()
def local_lm(x: Tensor, residual: Tensor, jacobian: Tensor,
             evaluate: Callable[[Tensor], Tensor], *,
             guard: Callable[[Tensor], bool], damping: float = 1e-2,
             trust_radius: float = 0.25, max_trials: int = 4,
             min_gain: float = 0.1, max_parameters: int = 64) -> Result:
    """One fixed-linearization LM transaction in normalized parameter coordinates.
    evaluate must return the same weighted residual layout as residual.
    guard must be pure and validate physical bounds before rendering.
    Does not mutate source or call any commit function. Explicit directional J for small groups only.
    """
    if x.ndim != 1 or residual.ndim != 1 or jacobian.shape != (residual.numel(), x.numel()):
        raise ValueError('incompatible shapes')
    if not 0 < x.numel() <= max_parameters or residual.numel() == 0:
        raise ValueError('invalid local problem size')
    if x.dtype not in (torch.float32, torch.float64) or any(t.dtype != x.dtype or t.device != x.device for t in (residual,jacobian)):
        raise ValueError('use consistent float32/64 device and dtype')
    if not (math.isfinite(damping) and 0 < damping <= 1e8 and math.isfinite(trust_radius) and trust_radius > 0 and 1 <= max_trials <= 16 and 0 < min_gain < 1):
        raise ValueError('invalid solver settings')
    if not all(bool(torch.isfinite(t).all()) for t in (x,residual,jacobian)):
        raise ValueError('nonfinite linearization')
    base = x.detach().clone()
    r = residual.detach(); j = jacobian.detach()
    before = float(0.5 * r.dot(r))
    h = j.T @ j; g = j.T @ r
    if not math.isfinite(before) or not bool(torch.isfinite(h).all() & torch.isfinite(g).all()):
        raise ValueError('nonfinite normal equations')
    diag = h.diagonal().clamp_min(max(float(h.diagonal().max()) * 1e-8, torch.finfo(x.dtype).eps))
    lam = damping; evals = 0; pred = 0.; rho = float('-inf'); reason = 'no_descent'
    for trial in range(1, max_trials + 1):
        chol, info = torch.linalg.cholesky_ex(h + torch.diag(lam * diag))
        if int(info) != 0:
            lam *= 10; reason = 'factorization'; continue
        delta = torch.cholesky_solve(-g[:, None], chol).squeeze(1)
        norm = torch.linalg.vector_norm(delta)
        if not bool(torch.isfinite(norm)):
            lam *= 10; reason = 'nonfinite_step'; continue
        delta = delta * torch.clamp(trust_radius / norm.clamp_min(torch.finfo(x.dtype).tiny), max=1.)
        pred = float(-g.dot(delta) - 0.5 * delta.dot(h @ delta))
        if not math.isfinite(pred) or pred <= 0:
            reason = 'no_descent'; break
        candidate = base + delta
        if not bool(torch.isfinite(candidate).all()) or not guard(candidate.clone()):
            lam *= 10; reason = 'guard'; continue
        out = evaluate(candidate.clone()); evals += 1
        if out.shape != r.shape or out.dtype != r.dtype or out.device != r.device:
            raise ValueError('candidate residual contract mismatch')
        if not bool(torch.isfinite(out).all()):
            lam *= 10; reason = 'nonfinite_candidate'; continue
        after = float(0.5 * out.dot(out))
        rho = (before - after) / pred
        if math.isfinite(rho) and after < before and rho >= min_gain:
            return Result(candidate.detach().clone(),True,'accepted',before,after,pred,rho,max(lam/3,1e-12) if rho>.75 else lam,trial,evals)
        lam *= 10; reason = 'insufficient_gain'
    return Result(base,False,reason,before,before,pred,rho,lam,trial,evals)


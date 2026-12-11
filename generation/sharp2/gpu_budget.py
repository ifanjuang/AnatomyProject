"""Conservative per-process CUDA allocator budget; no driver settings changed.
Estimates are admission heuristics, not measurements or guarantees of VRAM usage.
"""
import math
GIB=2**30


def budget(free,total):
    if not 0<free<=total: raise RuntimeError('Invalid CUDA memory information')
    reserve=max(2*GIB,math.ceil(.15*total))
    limit=free-reserve
    if limit<2*GIB: raise RuntimeError('Insufficient free GPU memory for Sharp2; close other GPU applications')
    return dict(free_bytes=int(free),total_bytes=int(total),headroom_bytes=int(reserve),allocator_limit_bytes=int(limit),fraction=limit/total)


def configure(torch,log):
    plan=budget(*torch.cuda.mem_get_info())
    torch.cuda.set_per_process_memory_fraction(plan['fraction'])
    log.info('GPU budget: free %.2f GiB; allocator ceiling %.2f GiB; headroom %.2f GiB (not a driver memory guarantee)',plan['free_bytes']/GIB,plan['allocator_limit_bytes']/GIB,plan['headroom_bytes']/GIB)
    return plan


def depth_admission(model,mp,plan,precision='auto'):
    if model not in ('s','b','l','h') or not math.isfinite(mp) or mp<=0:raise ValueError('Invalid depth admission input')
    # L envelope from the user's 4 MP/10.72 GiB and native/31.60 GiB logs.
    # S/B/H are deliberately conservative provisional estimates, not benchmarks.
    base,per_mp={'s':(2.,1.),'b':(4.,1.1),'l':(7.5,1.15),'h':(12.,1.5)}[model]
    factor=1.5 if precision=='fp32' else 1.
    cap=plan['allocator_limit_bytes']/GIB
    estimate=(base+per_mp*mp)*factor
    safe_mp=max(0.,math.floor((cap/factor-base)/per_mp*10)/10)
    if estimate>cap:
        suggestion=f'use Analysis resolution <= {safe_mp:.1f} MP or a smaller DP2 model' if safe_mp>=.1 else 'use a smaller DP2 model or free GPU memory'
        raise RuntimeError(f'DP2 memory preflight refused {mp:.2f} MP (heuristic {estimate:.2f} GiB > allocator ceiling {cap:.2f} GiB); {suggestion}. No silent downsampling.')
    return dict(model=model,inference_mp=mp,estimated_gib=estimate,advised_max_mp=safe_mp,heuristic=True,precision=precision)

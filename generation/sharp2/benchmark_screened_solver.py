"""Reproducible synthetic solver benchmark. No claims about real geometry.
Example: python benchmark_screened_solver.py --sizes 64 128 256 512 --device cuda
"""
import argparse
import json
import time
import torch
from robust_fusion import solve
from fusion_presets import resolve


def benchmark(sizes, device='cpu', iterations=1024, methods=('jacobi','multigrid')):
    rows=[]
    for n in sizes:
        d=torch.full((n,n),2.,device=device,dtype=torch.float32)
        a=torch.ones_like(d);K=d.new_tensor([[n,0,(n-1)/2],[0,n,(n-1)/2],[0,0,1]])
        normals=d.new_zeros(n,n,3);normals[...,0]=.2;normals[...,2]=-1
        for method in methods:
            if d.is_cuda:torch.cuda.synchronize(d.device);torch.cuda.reset_peak_memory_stats(d.device)
            t=time.perf_counter()
            out,r=solve(d,d,a,K,a,0,{**resolve()['settings'],'preconditioner':method,'iterations':iterations},normals=normals)
            if d.is_cuda:torch.cuda.synchronize(d.device)
            elapsed=time.perf_counter()-t
            slope=float((out[n//2,3*n//4]/2).log()-(out[n//2,n//4]/2).log())
            rows.append(dict(size=n,method=method,seconds=elapsed,accepted=r['guidance_applied'],pcg=r['pcg'],log_slope=slope,peak_allocated_bytes=torch.cuda.max_memory_allocated(d.device) if d.is_cuda else None))
    return dict(device=str(device),torch_version=torch.__version__,threads=torch.get_num_threads(),iterations=iterations,rows=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sizes',nargs='+',type=int,default=[64,128,256,512]);p.add_argument('--device',default='cpu');p.add_argument('--iterations',type=int,default=1024);p.add_argument('--methods',nargs='+',choices=['jacobi','multigrid'],default=['jacobi','multigrid']);p.add_argument('--threads',type=int,default=2);a=p.parse_args()
    if min(a.sizes)<2 or a.iterations<1 or a.threads<1:p.error('invalid benchmark parameters')
    torch.set_num_threads(a.threads)
    print(json.dumps(benchmark(a.sizes,a.device,a.iterations,a.methods),indent=2,allow_nan=False))

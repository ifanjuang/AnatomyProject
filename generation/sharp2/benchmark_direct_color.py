"""Reproducible SH0 color solver benchmark, CPU reference or native gsplat CUDA.
Synthetic target from the same rasterizer, fixed geometry; not image-quality evidence.
"""
import argparse
import json
import time
import numpy as np
import torch
from contextual_density import fit_rows
from reference_raster import ReferenceRaster
from raster_backend import RasterBackend


def benchmark(device='cpu',steps=(4,12,32,64)):
    raster=ReferenceRaster() if device=='cpu' else RasterBackend()
    results=[];w=h=64
    for name,xs,desired in [('single',[0.],[[.8,.2,.1]]),('overlap',[-.04,.04],[[.85,.1,.4],[.1,.85,.4]]),('dense_overlap',[-.05,-.015,.02,.055],[[.9,.05,.4],[.1,.8,.2],[.7,.1,.8],[.2,.7,.1]])]:
        n=len(xs);s=dict(ids=np.arange(n,dtype=np.int64),means=np.array([[x,0,2] for x in xs],np.float32),scales=np.tile(np.array([.075,.07,.004],np.float32),(n,1)),quats=np.tile(np.array([1.,0,0,0],np.float32),(n,1)),opacities=np.full(n,.6,np.float32),colors=np.full((n,3),.4,np.float32))
        t=lambda x:torch.as_tensor(x,device=device,dtype=torch.float32)
        p,q,sc,o,c=[t(s[k]) for k in ('means','quats','scales','opacities','colors')]
        K=t([[[180.,0,w/2],[0,180.,h/2],[0,0,1.]]]);view=torch.eye(4,device=device)[None]
        calls=0;latest={}
        sparse_enabled=device=='cuda' and raster.capabilities()['sparse_color_api_available']
        def render(col,opa):
            nonlocal calls
            calls+=1
            rgb,a,meta=raster(p,q,sc,opa,col,view,K,w,h,near_plane=.01,packed=True,rasterize_mode='classic')
            if sparse_enabled:latest['meta']=meta
            return rgb[0],a[0,...,0]
        def prepare(pixels):return raster.prepare_sparse_colors(latest.pop('meta'),pixels,n)
        with torch.no_grad():target,a=render(t(desired),o)
        fg=torch.ones_like(a,dtype=torch.bool)
        # Warm up both paths and native kernels; exclude this work from timings.
        for solver in ('adam','direct','cached'):fit_rows(s,np.arange(n),render,target,fg,~fg,2,device,solver=solver,prepare_sparse=prepare if sparse_enabled and solver=='cached' else None)
        for budget in steps:
            for solver in ('adam','direct','cached'):
                trials=[]
                for _ in range(3):
                    if device=='cuda':torch.cuda.synchronize();torch.cuda.reset_peak_memory_stats()
                    calls=0;start=time.perf_counter()
                    col,r=fit_rows(s,np.arange(n),render,target,fg,~fg,budget,device,solver=solver,prepare_sparse=prepare if sparse_enabled and solver=='cached' else None)
                    if device=='cuda':torch.cuda.synchronize()
                    trials.append((time.perf_counter()-start,calls,torch.cuda.max_memory_allocated() if device=='cuda' else None))
                rgb,_=render(t(col),o)
                mse=float((rgb-target).square().mean());obj=mse+r['color_regularization']*float((t(col)-c).square().mean())
                results.append(dict(scene=name,budget=budget,solver=solver,seconds_median=float(np.median([v[0] for v in trials])),raster_calls=trials[-1][1],sparse_calls=r.get('sparse_calls',0),cache_mode=r.get('cache_mode'),cache_fallback=r.get('cache_fallback'),peak_cuda_bytes=trials[-1][2],mse=mse,regularized_objective=obj,regularization=r['color_regularization'],best_step=r['best_step'],iterations=r.get('iterations'),projected_residual=r.get('projected_residual'),converged=r.get('converged')))
    return dict(device=device,backend=raster.version,torch=torch.__version__,threads=torch.get_num_threads(),synthetic_target_same_raster=True,results=results)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--device',choices=['cpu','cuda'],default='cpu');p.add_argument('--steps',nargs='+',type=int,default=[4,12,32,64]);p.add_argument('--output');a=p.parse_args();r=benchmark(a.device,a.steps);text=json.dumps(r,indent=2)
    if a.output:
        from pathlib import Path
        Path(a.output).write_text(text+'\n')
    print(text)

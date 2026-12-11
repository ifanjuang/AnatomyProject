"""CPU numerical reference benchmark; not a CUDA or real photograph benchmark."""
import json
import platform
import statistics
import time
import numpy as np
import torch
from local_geometry import propose_geometry
from test_local_geometry import scene


def run(repeats=5):
    s,rgb,raster,target,mask=scene()
    n=np.array([[0,0,1.]])
    cases={}
    for case in ('shift','joint','small_shift'):
        desired={k:v.copy() for k,v in s.items()}
        desired['means'][0,0]=.012 if case=='small_shift' else .025
        if case=='joint':
            desired['scales'][0,:2]*=[1.06,.96];desired['opacities'][0]=.62
        target=torch.tensor(raster(desired)[0]);base=float(np.mean((raster(s)[0]-target.numpy())**2))
        results={}
        for solver in ('gradient','gradient-line-search','lm'):
            times=[];result=None
            for i in range(repeats+1):
                calls=[0];info={}
                def render(*args):calls[0]+=1;return rgb(*args)
                start=time.perf_counter();variants=list(propose_geometry(s,[0],n,render,target,mask,solver='lm' if solver=='lm' else 'gradient',diagnostics=info));errors={}
                if solver=='gradient-line-search':
                    # Equal-call comparator: interpolate existing bounded gradient
                    # proposals in position/log-scale/logit coordinates.
                    original=dict(variants)
                    for key,fractions in [('joint',(.125,.25,.375,.625,.75)),('position',(.25,.5,.75))]:
                        a=original[key]
                        for f in fractions:
                            scale=s['scales']*np.exp(f*np.log(a['scales']/s['scales']))
                            o=torch.tensor(s['opacities']);q=torch.tensor(a['opacities']);opacity=torch.sigmoid(torch.logit(o)+f*(torch.logit(q)-torch.logit(o))).numpy()
                            variants.append((f'{key}-{f}',dict(means=s['means']+f*(a['means']-s['means']),scales=scale,opacities=opacity)))
                for name,attrs in variants:
                    trial=dict(s,**attrs);r=render(*[torch.as_tensor(trial[k]) for k in ('means','quats','scales','opacities','colors')]);errors[name]=float((r-target).square().mean())
                elapsed=time.perf_counter()-start
                if i:times.append(elapsed)
                best=min(errors,key=errors.get)
                result=dict(best=best,mse=errors[best],candidates=errors,raster_calls=calls[0],lm_status=info['lm_status'])
            result['median_ms']=statistics.median(times)*1000;results[solver]=result
        cases[case]=dict(initial_mse=base,results=results)
    return dict(device='cpu',platform=platform.platform(),processor=next((x.split(':',1)[1].strip() for x in open('/proc/cpuinfo') if x.startswith('model name')),platform.processor()) if platform.system()=='Linux' else platform.processor(),torch=torch.__version__,threads=torch.get_num_threads(),resolution=[64,64],gaussians=1,repeats=repeats,scope='fixed-color proposal generation plus one independent RGB raster per candidate; no transaction or color refit; equal-call gradient line-search comparator and original gradient baseline',cases=cases)


if __name__=='__main__':print(json.dumps(run(),indent=2))

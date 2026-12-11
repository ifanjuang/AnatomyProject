"""Synthetic CPU-reference / device-tensor transport parity, not a render benchmark."""
import argparse
import json
import time
import numpy as np
import torch
from scipy.spatial.transform import Rotation
from guarded_ray import GuardedRay
from hybrid_transport import transport as cpu_transport, STATUS
from hybrid_transport_torch import transport as tensor_transport, TorchGuardedRay


def covariance(s,q):
    root=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()*s[:,None,:]
    return root@root.transpose(0,2,1)


def benchmark(counts,device='cpu',chunk=4096):
    device=torch.device(device)
    if device.type=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable')
    d=np.full((256,256),2.,np.float32); warp=GuardedRay(d,d*1.1,256)
    tensor_warp=TorchGuardedRay(warp,device)
    rows=[]
    for count in counts:
        rng=np.random.default_rng(42)
        p=np.column_stack((rng.uniform(-.3,.3,(count,2)),rng.uniform(1.95,2.1,count)))
        s=rng.uniform(.005,.08,(count,3)); q=Rotation.random(count,random_state=8).as_quat()[:,[3,0,1,2]]
        p,s,q=[v.astype(np.float32) for v in (p,s,q)]
        t=[torch.as_tensor(v,device=device) for v in (p,s,q)]
        # Warm up both paths. Timings exclude warp creation and transfers.
        cpu_transport(warp,p[:16],s[:16],q[:16]);tensor_transport(tensor_warp,*(x[:16] for x in t))
        start=time.perf_counter();a=cpu_transport(warp,p,s,q,chunk=chunk);seconds_cpu=time.perf_counter()-start
        if device.type=='cuda':torch.cuda.synchronize(device);torch.cuda.reset_peak_memory_stats(device)
        start=time.perf_counter();b=tensor_transport(tensor_warp,*t,chunk=chunk)
        if device.type=='cuda':torch.cuda.synchronize(device)
        seconds_tensor=time.perf_counter()-start
        peak=torch.cuda.max_memory_allocated(device) if device.type=='cuda' else None
        c=[x.cpu().numpy() for x in b[:3]]; status=b[3]['status'].cpu().numpy()
        A=covariance(*a[1:3]); B=covariance(*c[1:3])
        rel=np.linalg.norm(A-B,axis=(1,2))/np.linalg.norm(A,axis=(1,2))
        rows.append(dict(count=count,cpu_seconds=seconds_cpu,tensor_seconds=seconds_tensor,peak_allocated_bytes=peak,
                         status_mismatches=int((a[3]['status']!=status).sum()),max_position_error=float(np.linalg.norm(a[0]-c[0],axis=1).max()),max_covariance_relative_error=float(rel.max()),
                         modes={v:int((status==k).sum()) for k,v in STATUS.items()}))
    return dict(device=str(device),torch_version=str(torch.__version__),threads=torch.get_num_threads(),input_dtype='float32',internal_dtype='float64',chunk=chunk,rows=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--counts',nargs='+',type=int,default=[1000,10000]);p.add_argument('--device',default='cpu');p.add_argument('--chunk',type=int,default=4096);p.add_argument('--threads',type=int,default=2);a=p.parse_args()
    if min(a.counts)<1 or a.chunk<1 or a.threads<1:p.error('invalid benchmark parameters')
    torch.set_num_threads(a.threads)
    print(json.dumps(benchmark(a.counts,a.device,a.chunk),indent=2,allow_nan=False))

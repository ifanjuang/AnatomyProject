"""Read-only HD visible anatomy comparison. No Gaussian mutation or publication."""
import argparse
import json
from pathlib import Path
import numpy as np
import torch
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from sapiens_guidance import prepare
from audit_pointmap_camera import audit
from anatomy_detail import propose
from normal_input import load_aligned_normals


def run(context, dp2, raw, output, *, normals=None, device='cpu', steps=16, mode='subject_relative'):
    if mode not in ('legacy','subject_relative','both'):raise ValueError('unknown detail mode')
    context,dp2,raw,out=map(lambda p:Path(p).resolve(),(context,dp2,raw,output))
    r,image,K=load(context); job=Path(r['job']).resolve(); shape=tuple(r['target_hw'])
    if out.exists() or any(out==p or out.is_relative_to(p) for p in (job,context)): raise ValueError('new report directory outside producer/context required')
    paths=dict(context=context/'context.json',image=image,dp2=dp2,pointmap=raw)
    if normals is not None: paths['normals']=Path(normals).resolve()
    hashes={k:digest(v) for k,v in paths.items()}
    def unchanged():
        if hashes!={k:digest(v) for k,v in paths.items()}: raise ValueError('HD inputs changed')
    with np.load(dp2,allow_pickle=False) as d:
        if str(d['context_sha256'].item())!=hashes['context'] or str(d['image_sha256'].item())!=hashes['image'] or str(d['representation'].item())!='camera_z_m' or not np.allclose(d['reference_intrinsics'],K,rtol=1e-8,atol=1e-6):raise ValueError('DP2 HD camera/RGB contract mismatch')
        z=d['depth']; f=float(d['focal_px'].item())
    if z.shape!=shape or z.dtype.kind!='f' or not np.isclose(f,K[0,0],rtol=1e-6,atol=1e-3):raise ValueError('DP2 HD raster/focal mismatch')
    n=None; nr=None
    if normals is not None:
        with np.load(normals,allow_pickle=False) as d:
            if str(d['context_sha256'].item())!=hashes['context'] or not np.allclose(d['reference_intrinsics'],K,rtol=1e-8,atol=1e-6):raise ValueError('normal HD camera contract mismatch')
            raw_hw=list(map(int,d['raw_inference_hw']))
        n,_,nr=load_aligned_normals(normals,image,shape); nr['raw_inference_hw']=raw_hw
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.hd_anatomy_qualification/1',status='incomplete',input_sha256=hashes,grid_hw=list(shape),reference_K=K.tolist(),normal_source=nr,detail_mode=mode,metric_validated=False,independent_view_validated=False,geometry_published=False)
    try:
        cam=audit(raw,image,float(K[0,0])); atomic_manifest(out/'camera.json',cam)
        if not cam['reprojection']['accepted']:
            unchanged();report['status']='camera_rejected';return report
        prepared=out/'prepared.npz';prepare(raw,image,prepared,reference_K=K,device=device)
        with np.load(prepared,allow_pickle=False) as d:
            human,alpha=d['depth'],d['alpha']; source=json.loads(str(d['source_contract'].item()))
        if source.get('adapter')!='sapiens2_transformers_v5.25_contract':raise ValueError('explicit Sapiens source required')
        with np.load(raw,allow_pickle=False) as d:
            report['pointmap_raw_inference_hw']=list(map(int,d['raw_inference_hw'])) if 'raw_inference_hw' in d else None
        report['sapiens_source']=source
        def tensor(x):return torch.as_tensor(x,dtype=torch.float32,device=device)
        args=(tensor(z),tensor(human),tensor(alpha),tensor(K)); report['variants']={}
        normal_variants=[('unconstrained',None)]+([('normal_gated',tensor(n))] if n is not None else [])
        variants=[(f'{m}_{name}' if mode=='both' else name,normal,m) for m in (('legacy','subject_relative') if mode=='both' else (mode,)) for name,normal in normal_variants]
        for name,normal,m in variants:
            maps,result=propose(*args,normals=normal,steps=steps,mode=m)
            arrays={k:v.cpu().numpy() for k,v in maps.items()}
            arrays.update(dp2=z,sapiens_unscaled=human,alpha=alpha,K=K,image_sha256=hashes['image'],convention='diagnostic_visible_axial_z_not_metric_validated')
            folder=out/name;folder.mkdir();np.savez_compressed(folder/'maps.npz',**arrays)
            result['maps_sha256']=digest(folder/'maps.npz');atomic_manifest(folder/'report.json',result)
            report['variants'][name]=dict(detail_mode=m,status=result['status'],normal_gate=result['normal_gate'],detail_pixels=result['detail_pixels'],report=f'{name}/report.json')
        unchanged();report['status']='diagnostic_complete';return report
    except Exception as e:
        report.update(status='failed',error=str(e));raise
    finally:atomic_manifest(out/'report.json',report)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('context');p.add_argument('dp2');p.add_argument('raw');p.add_argument('--normals');p.add_argument('--output',required=True);p.add_argument('--device',choices=('cpu','cuda'),default='cpu');p.add_argument('--steps',type=int,default=16);p.add_argument('--mode',choices=('legacy','subject_relative','both'),default='subject_relative');a=p.parse_args();print(json.dumps(run(a.context,a.dp2,a.raw,a.output,normals=a.normals,device=a.device,steps=a.steps,mode=a.mode),indent=2,allow_nan=False))

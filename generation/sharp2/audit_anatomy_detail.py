"""Read-only SAPIENS-first vs DP2 ablation on a sealed Sharp2 still job.
Requires accepted explicit pointmap projection and identical cached RGB. No PLY export.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import torch
from camera_contract import intrinsics
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from anatomy_detail import propose


def run(job,prepared,output,*,normals=None,device='cpu',steps=16,strength=.5,max_log=.015,use_embedded_normals=True):
    from native_reference import verify
    from normal_input import load_aligned_normals
    job,prepared,out=map(lambda p:Path(p).resolve(),(job,prepared,output))
    if out==job or out.is_relative_to(job) or out.exists():raise ValueError('new output directory outside producer job required')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta['kind']!='image' or len(meta['frames'])!=1 or float(meta.get('metric_scale',1))!=1:raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name'];r=verify(job,frame);shape=tuple(r['image_hw']);K=intrinsics(r['focal_px'],shape)
    image=job/'cache'/f'{frame}.png';depth=job/'cache'/f'{frame}.npz'
    paths=dict(image=image,depth=depth,pointmap=prepared,animation=job/'animation.json',native_manifest=job/'native_reference'/f'{frame}.json',native_ply=job/'native_reference'/f'{frame}.ply')
    if normals is not None:paths['normals']=Path(normals).resolve()
    hashes={k:digest(v) for k,v in paths.items()}
    if hashes['image']!=r['source_sha256']['image'] or hashes['depth']!=r['source_sha256']['depth_cache'] or hashes['native_ply']!=r['ply_sha256']:raise ValueError('native source mismatch')
    with np.load(depth,allow_pickle=False) as d:dp=d['depth']
    with np.load(prepared,allow_pickle=False) as d:
        if str(d['image_sha256'].item())!=hashes['image'] or str(d['convention'].item())!='camera_z_m_aligned':raise ValueError('aligned pointmap RGB contract required')
        if 'reference_intrinsics' not in d or 'reprojection_report' not in d or not np.allclose(d['reference_intrinsics'],K,rtol=1e-8,atol=1e-6) or json.loads(str(d['reprojection_report'].item())).get('accepted') is not True:raise ValueError('accepted pointmap camera contract required')
        human,alpha=d['depth'],d['alpha'];contract=json.loads(str(d['source_contract'].item()))
        if contract.get('adapter')!='sapiens2_transformers_v5.25_contract':raise ValueError('explicit native SAPIENS model provenance required')
        embedded='normals' in d
    if dp.shape!=shape or human.shape!=shape or alpha.shape!=shape:raise ValueError('aligned raster required')
    n=None;nr=None
    if normals is not None or (embedded and use_embedded_normals):n,_,nr=load_aligned_normals(normals or prepared,image,shape)
    def tensor(x):return torch.as_tensor(np.asarray(x),dtype=torch.float32,device=device)
    maps,report=propose(tensor(dp),tensor(human),tensor(alpha),tensor(K),normals=None if n is None else tensor(n),steps=steps,strength=strength,max_log=max_log)
    arrays={k:v.cpu().numpy() for k,v in maps.items()};arrays.update(dp2=dp,sapiens_unscaled=human,alpha=alpha,K=K,image_sha256=hashes['image'],convention='diagnostic_visible_axial_z_not_metric_validated')
    if hashes!={k:digest(v) for k,v in paths.items()}:raise ValueError('input changed during audit')
    out.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(out/'maps.npz',**arrays)
    report.update(schema='sharp2.anatomy_detail_audit/1',input_sha256=hashes,grid_hw=list(shape),reference_intrinsics=K.tolist(),sapiens_source=contract,normal_source=nr,maps_sha256=digest(out/'maps.npz'),resolution='existing processed cache only; no native-HD or independent detail validation')
    atomic_manifest(out/'report.json',report);return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job');p.add_argument('prepared');p.add_argument('--output',required=True);p.add_argument('--normals');p.add_argument('--device',choices=('cpu','cuda'),default='cpu');p.add_argument('--steps',type=int,default=16);p.add_argument('--strength',type=float,default=.5);p.add_argument('--max-log',type=float,default=.015);a=p.parse_args();print(json.dumps(run(a.job,a.prepared,a.output,normals=a.normals,device=a.device,steps=a.steps,strength=a.strength,max_log=a.max_log),indent=2,allow_nan=False))

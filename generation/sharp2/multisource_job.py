"""Offline, opt-in R0 -> R1 diagnostic for a sealed Enhanced still.
No inference, no topology edits, no replacement of the producer job. Use exact
processed RGB, not the original uncropped photo. R1 is a single-view candidate.
"""
import argparse
from collections import namedtuple
import json
from pathlib import Path
import time
import uuid

import numpy as np
from PIL import Image
import torch

from camera_contract import intrinsics
from geometry_evidence import DepthObservation, NormalObservation, propose
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from source_adapters import moge3_prediction

G = namedtuple('G', 'mean_vectors singular_values quaternions colors opacities')
MAX_PIXELS = 1_100_000  # first bounded native pilot, no implicit downsampling


def _scalar(data, key):
    value = data[key].item()
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'Invalid {key}')
    return value


def _sources(sapiens, moge, image, K, d, out, *, include_moge_normals=False):
    """Use validated native adapters; no arbitrary aligned-array attestation."""
    sha = digest(image)
    t = lambda x: torch.as_tensor(np.array(x, copy=True), dtype=d.dtype, device=d.device)
    camera = t(K)
    observations, normal, reports = [], None, []
    normal_sources=[]
    if sapiens is not None:
        from sapiens_guidance import prepare
        path = out / 'sapiens.aligned.npz'
        raw_sha = digest(sapiens)
        prepare(sapiens, image, path, reference_K=K, device=str(d.device))
        with np.load(path, allow_pickle=False) as p:
            contract = json.loads(_scalar(p, 'source_contract'))
            reprojection = json.loads(_scalar(p, 'reprojection_report'))
            if contract.get('adapter') != 'sapiens2_transformers_v5.25_contract' or reprojection.get('accepted') is not True:
                raise ValueError('Expected native SAPIENS2 with accepted reprojection')
            if _scalar(p, 'source_sha256') != raw_sha or _scalar(p, 'image_sha256') != sha:
                raise ValueError('SAPIENS source changed')
            model, revision = contract['model_id'], contract['model_revision']
            support = t(p['alpha'])
            observations.append(DepthObservation(model, 'sapiens2', revision, sha, camera, t(p['depth']), support, True))
            if 'normals' in p:
                if _scalar(p, 'normal_convention') != 'camera_xyz_aligned':
                    raise ValueError('Unknown SAPIENS normal convention')
                normal = NormalObservation(model + ':normal', 'sapiens2', revision, sha, camera, t(p['normals']), support, True)
                normal_sources.append(normal)
            reports.append(dict(family='sapiens2',raw_sha256=raw_sha,aligned_sha256=digest(path),contract=contract,reprojection=reprojection,
                                normal_provenance='bundled_with_pointmap_not_independent' if normal else None))
        if digest(sapiens) != raw_sha:
            raise ValueError('SAPIENS input changed')
    if moge is not None:
        raw_sha = digest(moge)
        with np.load(moge, allow_pickle=False) as p:
            if _scalar(p, 'image_sha256') != sha:
                raise ValueError('MoGe RGB digest mismatch')
            model, revision = _scalar(p,'model_id'), _scalar(p,'model_revision')
            z, mk, valid, contract = moge3_prediction(p, tuple(d.shape), model_id=model,model_revision=revision,metric_checkpoint=p['metric_checkpoint'].item() is True)
            # This pilot admits only the identical raster/camera (numerical tolerance).
            # Do not silently reinterpret native depth along different camera rays.
            if not np.allclose(mk,K,rtol=0,atol=.001):
                raise ValueError('MoGe camera differs from reference; use fixed reference FOV or a separately qualified alignment')
            observations.append(DepthObservation(model,'moge3',revision,sha,camera,t(z),t(valid),True))
            if include_moge_normals and 'normal' in p:
                if _scalar(p,'normal_convention')!='moge3_opencv_xyz':raise ValueError('unverified MoGe normal axes')
                n=t(p['normal'])
                if n.shape!=(*d.shape,3):raise ValueError('invalid native MoGe normal grid')
                length=n.norm(dim=-1);support=t(valid)* (torch.isfinite(n).all(-1)&((length-1).abs()<=.05)).to(d.dtype)
                normal_sources.append(NormalObservation(model+':normal','moge3',revision,sha,camera,n,support,True))
            reports.append(dict(family='moge3',raw_sha256=raw_sha,contract=contract,reference_camera_tolerance_px=.001))
        if digest(moge)!=raw_sha:raise ValueError('MoGe input changed')
    return observations, tuple(normal_sources) if include_moge_normals and normal_sources else normal, reports


def transport_support(e):
    """Keep the old full-admission guard and reject both ends of internal cuts.
    GeometryEvidence weights remain heuristic. Never promote partial alpha to 1.
    """
    w = e['weight'].clone()
    active = w >= .999
    x = active[:, :-1] & active[:, 1:] & ~e['edge_x']
    y = active[:-1] & active[1:] & ~e['edge_y']
    cut = torch.zeros_like(active)
    cut[:, :-1] |= x; cut[:, 1:] |= x
    cut[:-1] |= y; cut[1:] |= y
    return torch.where(cut, 0., w)


def run(job, output, *, sapiens=None, moge=None, device='cuda', transport=False, backend=None, preset='balanced'):
    if not (sapiens or moge):raise ValueError('Select at least one native source')
    if device not in ('cpu','cuda') or (transport and device=='cpu' and backend is None):raise ValueError('Transport needs CUDA (or injected test backend)')
    job=Path(job).resolve(strict=True); out=Path(output).resolve()
    if out==job or out.is_relative_to(job):raise ValueError('Use a new report directory outside the producer job')
    if device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable')
    # Reuse the already qualified strict R0 cache, native PLY and digest gate.
    from refine_surface import reference
    from enhanced_ply import inspect, to_linear, write
    from ply_audit import columns
    from refine_direct import RGB_FIELDS
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta.get('kind')!='image' or len(meta.get('frames',[]))!=1:raise ValueError('Expected single still')
    m=meta['frames'][0]; frame=m['name']; h,w=m['height'],m['width']; f=float(m['focal_px'])
    if type(h) is not int or type(w) is not int or min(h,w)<2 or h*w>MAX_PIXELS:raise ValueError('Pilot needs processed grid <= 1.1 MP; rebuild R0 with --max-mp 1')
    ply,v,*_=reference(job,frame,1.,enhanced=True)
    image=job/'cache'/f'{frame}.png'; metric=job/'metric_artifacts'/f'{frame}.npy'
    inputs={'ply':ply,'image':image,'depth':metric,'cache':job/'cache/complete.json','animation':job/'animation.json','metric_manifest':job/'metric_local.json'}
    if sapiens:inputs['sapiens']=Path(sapiens).resolve(strict=True)
    if moge:inputs['moge']=Path(moge).resolve(strict=True)
    hashes={k:digest(p) for k,p in inputs.items()}
    # Revalidate against the frozen digests before taking any source observations.
    reference(job,frame,1.,enhanced=True)
    out.mkdir(parents=True,exist_ok=False)
    report=dict(status='failed',method='multisource_R0_R1_pilot',input_sha256=hashes,job=str(job),
                frame=frame,device=device,metric_validated=False,independent_view_validated=False,
                topology_changed=False,output=None,transport_requested=transport)
    started=time.perf_counter()
    try:
        if device=='cuda':torch.cuda.reset_peak_memory_stats()
        K=intrinsics(f,(h,w)); d=torch.as_tensor(np.load(metric,allow_pickle=False),device=device,dtype=torch.float32)
        if d.shape!=(h,w):raise ValueError('Unexpected metric raster')
        obs,norm,source_reports=_sources(sapiens,moge,image,K,d,out)
        target,e,solver=propose(d,torch.as_tensor(K,device=device,dtype=d.dtype),hashes['image'],obs,normal=norm,preset=preset)
        support=transport_support(e)
        cpu=lambda x:x.detach().cpu().numpy()
        np.savez_compressed(out/'evidence.npz', reference=cpu(d),candidate=cpu(target),transport_admission=cpu(support),intrinsics=K,
                            **{k:cpu(e[k]) for k in ('target','weight','source_count','source_bits','spread_log','conflict','local_rejection','edge_x','edge_y')},
                            **({'normal_admitted':cpu(e['normal_admitted'])} if 'normal_admitted' in e else {}))
        report.update(status='diagnostic',sources=source_reports,evidence=e['report'],solver=solver,
                      evidence_sha256=digest(out/'evidence.npz'),full_transport_support=int((support>=.999).sum()))
        # Release aligned source maps before the raster phase.
        reference_np,target_np,support_np=map(cpu,(d,target,support))
        del obs,norm,d,target,e,support
        if device=='cuda':torch.cuda.empty_cache()
        if transport and solver.get('guidance_applied'):
            from enhanced_transaction import apply
            from gaussian_store import GaussianStore
            with Image.open(image) as im:rgb=np.asarray(im.convert('RGB'))
            def ten(x):return torch.as_tensor(np.array(x,copy=True),device=device,dtype=torch.float32)
            # Strict native RGB convention; no clipping of material outliers.
            c=.5+.28209479177387814*columns(v,RGB_FIELDS)
            if np.any((c<-1e-6)|(c>1+1e-6)):raise ValueError('Invalid native SHARP colors')
            g=G(ten(columns(v,('x','y','z')))[None],ten(columns(v,('scale_0','scale_1','scale_2'))).exp()[None],
                ten(columns(v,('rot_0','rot_1','rot_2','rot_3')))[None],ten(to_linear(np.clip(c,0,1)))[None],ten(v['opacity']).sigmoid()[None])
            candidate,decision=apply(g,reference_np,target_np,support_np,rgb,f,backend=backend,transport_mode='hybrid-torch')
            report['transport']=decision
            report['status']='rollback'
            if decision['status']=='accepted':
                def state(x):return dict(ids=np.arange(len(v),dtype=np.int64),means=cpu(x.mean_vectors[0]),scales=cpu(x.singular_values[0]),quats=cpu(x.quaternions[0]),colors=cpu(x.colors[0]),opacities=cpu(x.opacities[0]))
                orig,final=state(g),state(candidate)
                GaussianStore.validate(final)
                if any(not np.array_equal(orig[k],final[k]) for k in ('ids','colors','opacities')):raise ValueError('Transport changed protected attributes')
                # Output is an independent R1 candidate, not an Enhanced input job.
                dest=out/'R1'/f'{frame}.ply';dest.parent.mkdir()
                if any(digest(p)!=hashes[k] for k,p in inputs.items()):raise ValueError('Input changed during transaction')
                write(dest,final,f,w,h,source_vertices=v,original_state=orig)
                inspect(dest,f,w,h,mmap=False)
                report.update(status='accepted_single_view_candidate',output=str(dest),output_sha256=digest(dest))
        elif transport:
            report.update(status='rollback',transport=dict(status='rollback',reason='no_numerical_candidate'))
        if any(digest(p)!=hashes[k] for k,p in inputs.items()):raise ValueError('Input changed during run')
        return report
    except BaseException as exc:
        # New directory owned by this invocation. Do not retain an unqualified PLY.
        (out/'R1'/f'{frame}.ply').unlink(missing_ok=True)
        report.update(status='failed',output=None,error=str(exc));report.pop('output_sha256',None)
        raise
    finally:
        report['elapsed_s']=time.perf_counter()-started
        if device=='cuda':report['peak_allocated_gib']=torch.cuda.max_memory_allocated()/2**30;report['peak_reserved_gib']=torch.cuda.max_memory_reserved()/2**30
        try:
            atomic_manifest(out/'report.json',report)
        except BaseException:
            # Never leave an accepted-looking PLY without its decision report.
            (out/'R1'/f'{frame}.ply').unlink(missing_ok=True)
            raise


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--sapiens',type=Path);p.add_argument('--moge',type=Path);p.add_argument('--output',type=Path);p.add_argument('--device',choices=['cpu','cuda'],default='cuda');p.add_argument('--transport',action='store_true');p.add_argument('--preset',default='balanced');a=p.parse_args()
    out=a.output or a.job.resolve().parent/('multisource-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    report=run(a.job,out,sapiens=a.sapiens,moge=a.moge,device=a.device,transport=a.transport,preset=a.preset)
    print('SHARP2_MULTISOURCE_REPORT='+str(out/'report.json'));print('Status: '+report['status'])

if __name__=='__main__':main()

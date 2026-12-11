"""9E: sealed HD evidence batch, one model subprocess at a time.
Never changes a producer, shares cameras, or declares a real binding qualified.
"""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import numpy as np
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from qualify_real_binding import require, read_json

ROOT = Path(__file__).resolve().parent
STAGES = ('dp2', 'mask', 'normals', 'segmentation', 'rdf')


def token(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,80}', value) is not None, 'invalid case label')
    require(value.upper() not in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}, 'reserved Windows case label')
    return value


def fov_y(K, hw):
    h, w = hw
    expected = np.array([[K[0,0], 0, (w-1)/2], [0, K[0,0], (h-1)/2], [0,0,1.]])
    require(np.allclose(K, expected, rtol=0, atol=1e-6) and K[0,0]>0, 'RDF fixed FOV requires centred scalar K')
    return math.degrees(2*math.atan(h/(2*K[1,1])))


def cases(prepared, selected=()):
    """Keep case set in ID: physical and DP2 SubjectA are not distinct images."""
    result = {}; manifests = {}; inventory = None
    for label, file in prepared:
        token(label); p=Path(file).resolve(strict=True)
        require(label.lower() not in {x.lower() for x in manifests}, 'duplicate case set')
        d=read_json(p); h=digest(p)
        require(d['schema']=='sharp2.9e.prepared_views/1' and isinstance(d['views'],dict), 'invalid prepared report')
        require(digest(p)==h, 'prepared report changed')
        if inventory is None: inventory=d['inventory_sha256']
        require(d['inventory_sha256']==inventory, 'mixed inventories')
        manifests[label]={'path':str(p),'sha256':h}
        require(len({k.lower() for k in d['views']})==len(d['views']), 'case-insensitive view collision')
        for id, row in d['views'].items():
            token(id); result[f'{label}:{id}']=row
    require(bool(result), 'no prepared views')
    require(len(set(selected))==len(selected) and set(selected)<=set(result), 'unknown or duplicate selected case')
    return {k:v for k,v in result.items() if not selected or k in selected},manifests


def check_context(row):
    require(row['status']=='context_ready', 'context not ready')
    ctx=Path(row['context']).resolve(strict=True); r,image,K=load(ctx)
    require(digest(ctx/'context.json')==row['context_sha256'] and digest(image)==row['rgb_sha256'], 'prepared context seal mismatch')
    require(Path(row['job']).resolve()==Path(r['job']).resolve() and row['frame']==r['frame'], 'prepared job mismatch')
    require(tuple(row['target_hw'])==tuple(r['target_hw']) and np.allclose(K,row['K'],rtol=0,atol=1e-8), 'prepared camera mismatch')
    require(digest(row['image'])==row['source_sha256'], 'original image changed')
    require(all(digest(p)==s for p,s in r['source_sha256'].items()), 'producer seal mismatch')
    return ctx,r,image,K


def command(stage, ctx, r, image, K, dest, args):
    if stage=='rdf':
        require(args.rdf_python and args.rdf_repo, 'RDF requires explicit separate interpreter and repository')
        py=Path(args.rdf_python).resolve(strict=True); repo=Path(args.rdf_repo).resolve(strict=True)
        require(py!=Path(sys.executable).resolve(), 'RDF must use a separate worker')
        from rdf_native_export import verify
        verify(repo)
        for name in ('weights/realdenseface/vitb.pth','weights/flame/flame2023.pkl','weights/flame/flame_assets.npz','weights/facebox/face_box.pth'):
            require((repo/name).is_file(), 'missing RDF asset: '+name)
        return [str(py),str(ROOT/'rdf_native_export.py'),str(repo),str(image),'--output',str(dest),'--fov-y',str(fov_y(K,r['target_hw']))]
    if stage=='segmentation':
        require(re.fullmatch('[a-f0-9]{40}',args.seg_revision or '') is not None,'explicit full segmentation checkpoint revision required')
        cmd=[sys.executable,str(ROOT/'hd_semantics.py'),'infer',str(ctx),'--output',str(dest),'--model',args.seg_model,'--revision',args.seg_revision]
        if args.allow_download:cmd+=['--allow-download']
        return cmd
    cmd=[sys.executable,str(ROOT/'hd_evidence.py'),str(ctx),stage,'--output',str(dest)]
    if stage=='dp2': cmd+=['--model',args.depth_model]
    if stage in ('mask','normals'):
        rev=args.mask_revision if stage=='mask' else args.normal_revision
        require(re.fullmatch('[a-f0-9]{40}',rev or '') is not None, 'explicit full checkpoint revision required for '+stage)
        cmd+=['--revision',rev]
        if stage=='normals':
            a=np.asarray(args.normal_axes,dtype=float)
            require(a.shape==(3,3) and np.isfinite(a).all() and np.allclose(a@a.T,np.eye(3),atol=1e-6), 'explicit reviewed normal axes required')
            cmd+=['--model',args.normal_model,'--axes',json.dumps(a.tolist())]
            precision=getattr(args,'normal_precision','auto')
            require(precision in ('auto','bf16','fp16','fp32'),'invalid normal precision')
            if precision!='auto':cmd+=['--precision',precision]
        if args.allow_download:cmd+=['--allow-download']
    return cmd


def validate_result(stage, dest, ctx, r, image, K, args):
    if stage=='rdf':
        seal=read_json(dest/'complete.json')
        require(set(seal)=={'native_mesh.npz','native_parameters.npz'} and all(digest(dest/k)==s for k,s in seal.items()), 'RDF seal mismatch')
        from facial_replay import run
        rep=run(ctx,dest/'native_mesh.npz',dest/'replay.npz')
        return dict(status='camera_replay_passed' if rep['native_camera_equal'] else 'camera_mismatch',report=rep,artifact=str(dest/'native_mesh.npz'),artifact_sha256=seal['native_mesh.npz'])
    from prepare_9e_binding import sealed_npz
    p,rep=sealed_npz(dest,'sharp2.hd_evidence/1',stage)
    require(rep['context_sha256']==digest(ctx/'context.json') and rep['rgb_sha256']==digest(image) and tuple(rep['target_hw'])==tuple(r['target_hw']), 'HD result context mismatch')
    if stage=='dp2':require(rep['model']=='depthpro2-'+args.depth_model,'depth model mismatch')
    if stage=='mask':require(rep['revision']==args.mask_revision,'mask revision mismatch')
    if stage=='segmentation':require(rep['revision']==args.seg_revision and rep['model']==args.seg_model,'segmentation model mismatch')
    if stage=='normals':require(rep['revision']==args.normal_revision and rep['model']==args.normal_model and np.allclose(rep['axes'],args.normal_axes,rtol=0,atol=0),'normal model mismatch')
    if stage=='normals' and getattr(args,'normal_precision','auto')!='auto':require(rep.get('precision')==args.normal_precision,'normal precision mismatch')
    with np.load(p,allow_pickle=False) as a:
        require(str(a['image_sha256'].item())==rep['rgb_sha256'] and str(a['context_sha256'].item())==rep['context_sha256'],'HD result embedded seal mismatch')
        if stage!='mask':require(np.allclose(a['reference_intrinsics'],K,rtol=0,atol=1e-8),'HD result camera mismatch')
        hw=tuple(r['target_hw'])
        if stage=='dp2':
            z=a['depth'];require(z.shape==hw and np.any(np.isfinite(z)&(z>0)) and str(a['representation'].item())=='camera_z_m','invalid HD depth')
        elif stage=='mask':
            z=a['alpha'];require(z.shape==hw and np.isfinite(z).all() and np.all((z>=0)&(z<=1)) and np.any(z>=.99) and np.any(z<=.01),'invalid HD alpha')
        elif stage=='normals':
            z=a['normals'];require(z.shape==(*hw,3) and np.any(np.isfinite(z).all(-1)) and str(a['normal_convention'].item())=='camera_xyz_aligned','invalid HD normals')
        elif stage=='segmentation':
            from hd_semantics import labels_contract
            names=json.loads(str(a['id2label_json'].item()));require(names==rep['id2label'],'segmentation taxonomy mismatch');labels_contract(a['labels'],names,hw)
    return dict(status='evidence_ready',report=rep,artifact=str(p),artifact_sha256=digest(p))


def run(args, execute=subprocess.run):
    selected,manifests=cases(args.prepared,args.case);out=Path(args.output).resolve()
    protected=[ROOT,*[Path(m['path']).parent for m in manifests.values()]]
    for row in selected.values():
        for key in ('context','job'):
            if row.get(key):protected.append(Path(row[key]).resolve())
        if row.get('image'):protected.append(Path(row['image']).resolve().parent)
    if args.rdf_repo:protected.append(Path(args.rdf_repo).resolve())
    require(not out.exists() and all(not out.is_relative_to(p) for p in protected),'new output outside sources and prepared report folders required')
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.9e.evidence_batch/1',prepared=manifests,stage=args.stage,execute=bool(args.run),cases={},F_ready=False,real_anatomy_validated=False)
    for key,row in selected.items():
        label,id=key.split(':'); base=out/label/id; base.mkdir(parents=True,exist_ok=False); dest=base/args.stage
        entry={'source_sha256':row.get('source_sha256'),'context':row.get('context'),'status':'blocked'};report['cases'][key]=entry
        try:
            ctx,r,image,K=check_context(row)
            cmd=command(args.stage,ctx,r,image,K,dest,args)
            entry.update(command=cmd,focal_px=float(K[0,0]),target_hw=r['target_hw'],fov_y_deg=fov_y(K,r['target_hw']),status='planned')
            if args.run:
                log=base/'worker.log';entry['log']=str(log)
                with log.open('wb') as fd:
                    proc=execute(cmd,cwd=ROOT,stdout=fd,stderr=subprocess.STDOUT,check=False)
                entry['returncode']=proc.returncode
                require(proc.returncode==0, 'model subprocess failed; see worker.log')
                check_context(row)
                entry.update(validate_result(args.stage,dest,ctx,r,image,K,args))
        except Exception as exc:
            entry.update(status='blocked',error=f'{type(exc).__name__}: {exc}')
        print(key,entry['status'],entry.get('error',''),flush=True)
        atomic_manifest(out/'batch-report.json',report)
    require(all(digest(m['path'])==m['sha256'] for m in manifests.values()),'prepared reports changed during batch')
    good={'evidence_ready','camera_replay_passed'} if args.run else {'planned'}
    report['status']='complete' if all(x['status'] in good for x in report['cases'].values()) else 'partial_or_blocked'
    atomic_manifest(out/'batch-report.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepared',nargs=2,action='append',required=True,metavar=('LABEL','REPORT'))
    p.add_argument('--case',action='append',default=[],help='LABEL:VIEW_ID; repeat, defaults to all')
    p.add_argument('--stage',choices=STAGES,required=True);p.add_argument('--output',required=True);p.add_argument('--run',action='store_true')
    p.add_argument('--depth-model',choices=('s','b','l','h'),default='l');p.add_argument('--mask-revision');p.add_argument('--normal-revision');p.add_argument('--normal-model',default='facebook/sapiens2-normal-1b');p.add_argument('--normal-axes',type=json.loads);p.add_argument('--normal-precision',choices=('auto','bf16','fp16','fp32'),default='auto');p.add_argument('--allow-download',action='store_true')
    p.add_argument('--seg-model',default='facebook/sapiens2-seg-1b');p.add_argument('--seg-revision');p.add_argument('--rdf-python');p.add_argument('--rdf-repo');a=p.parse_args();r=run(a);print('Report:',Path(a.output)/'batch-report.json');return 0 if r['status']=='complete' else 1

if __name__=='__main__':raise SystemExit(main())

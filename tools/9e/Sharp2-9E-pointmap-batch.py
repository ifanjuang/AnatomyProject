"""Read-only 9E pointmap diagnostic. Reuses sealed matting evidence.
The explicit axes hypothesis is never treated as independently certified.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import numpy as np


def run(repo, mask_report, output, revision, axes, *, model='facebook/sapiens2-pointmap-1b', cases=(), execute=subprocess.run):
    repo=Path(repo).resolve(strict=True)
    sys.path.insert(0,str(repo))
    from prepare_9e_evidence import cases as prepared_cases, check_context
    from prepare_9e_binding import sealed_npz
    from metric_integrity import digest
    from metric_artifacts import atomic_manifest
    from audit_pointmap_camera import audit
    from qualify_real_binding import read_json, require
    source=Path(mask_report).resolve(strict=True); out=Path(output).resolve()
    require(re.fullmatch('[a-f0-9]{40}',revision or '') is not None,'full model revision required')
    require(model in {f'facebook/sapiens2-pointmap-{s}' for s in ('0.4b','0.8b','1b','5b')},'unsupported model')
    axes=np.asarray(axes,dtype=float)
    require(axes.shape==(3,3) and np.isfinite(axes).all() and np.allclose(axes@axes.T,np.eye(3),atol=1e-6),'orthogonal axes hypothesis required')
    source_hash=digest(source); data=read_json(source)
    require(data['schema']=='sharp2.9e.evidence_batch/1' and data['stage']=='mask' and data['execute'] is True,'executed matting batch required')
    manifest=data['prepared']; require(all(digest(v['path'])==v['sha256'] for v in manifest.values()),'prepared manifest changed')
    rows,_=prepared_cases([(k,v['path']) for k,v in manifest.items()])
    selected=list(cases) if cases else list(data['cases'])
    require(bool(selected) and len(set(selected))==len(selected) and set(selected)<=set(data['cases']) and set(selected)<=set(rows),'unknown or duplicate case')
    protected=[repo,source.parent,*[Path(v['path']).resolve().parent for v in manifest.values()]]
    for key in selected:
        row=rows[key];protected.extend(Path(row[k]).resolve() for k in ('job','context'));protected.append(Path(row['image']).resolve().parent)
        protected.append(Path(data['cases'][key]['artifact']).resolve().parent)
    require(not out.exists() and all(not out.is_relative_to(p) for p in protected),'new output outside sources required')
    out.mkdir(parents=True,exist_ok=False)
    result=dict(schema='sharp2.9e.pointmap_batch/1',status='running',model=model,revision=revision,axes_hypothesis=axes.tolist(),axes_independently_validated=False,mask_report_sha256=source_hash,cases={},F_ready=False,geometry_published=False,metric_validated=False)
    for index,key in enumerate(selected,1):
        print(f'[{index}/{len(selected)}] Pointmap {key}',flush=True)
        entry={'status':'running'};result['cases'][key]=entry;atomic_manifest(out/'batch-report.json',result)
        try:
            row=rows[key]; prev=data['cases'][key]; ctx,r,image,K=check_context(row)
            require(prev['status']=='evidence_ready' and prev['returncode']==0 and prev['source_sha256']==row['source_sha256'] and Path(prev['context']).resolve()==ctx,'mask case not ready or mismatched')
            mask=Path(prev['artifact']).resolve(strict=True); p,rep=sealed_npz(mask.parent,'sharp2.hd_evidence/1','mask')
            ch=digest(ctx/'context.json'); sha=digest(image); mh=digest(mask)
            require(p.resolve()==mask and mh==prev['artifact_sha256'] and rep['context_sha256']==ch and rep['rgb_sha256']==sha and tuple(rep['target_hw'])==tuple(r['target_hw']),'mask seal mismatch')
            with np.load(mask,allow_pickle=False) as a:
                alpha=a['alpha'];require(str(a['context_sha256'].item())==ch and str(a['image_sha256'].item())==sha and alpha.shape==tuple(r['target_hw']) and np.isfinite(alpha).all() and np.all((alpha>=0)&(alpha<=1)) and np.any(alpha>.8),'invalid matting artifact')
            label,view=key.split(':'); base=out/label/view;base.mkdir(parents=True); raw=base/'pointmap.npz'
            cmd=[sys.executable,'-u',str(repo/'sapiens_hf_export.py'),str(image),str(mask),str(raw),'--axes',json.dumps(axes.tolist()),'--model',model,'--revision',revision]
            entry.update(command=cmd,context=str(ctx),context_sha256=ch,mask_sha256=mh,focal_px=float(K[0,0]))
            proc=execute(cmd,cwd=repo,check=False);entry['returncode']=proc.returncode
            require(proc.returncode==0,'pointmap worker failed')
            check_context(row);require(digest(mask)==mh and digest(source)==source_hash,'input changed')
            with np.load(raw,allow_pickle=False) as a:
                require(str(a['model_id'].item())==model and str(a['model_revision'].item())==revision and str(a['mask_sha256'].item())==mh and np.array_equal(a['axes'],axes) and str(a['image_sha256'].item())==sha,'pointmap provenance mismatch')
            report=audit(raw,image,float(K[0,0]));atomic_manifest(base/'camera.json',report)
            entry.update(status='camera_compatible_candidate' if report['reprojection']['accepted'] else 'camera_rejected',artifact=str(raw),artifact_sha256=digest(raw),camera_report=report)
        except Exception as exc:
            entry.update(status='blocked',error=f'{type(exc).__name__}: {exc}')
        print(key,entry['status'],entry.get('error',''),flush=True);atomic_manifest(out/'batch-report.json',result)
    require(digest(source)==source_hash and all(digest(v['path'])==v['sha256'] for v in manifest.values()),'source manifests changed')
    states=[x['status'] for x in result['cases'].values()]
    result['status']='partial_or_blocked' if 'blocked' in states else ('camera_rejections' if 'camera_rejected' in states else 'diagnostic_complete')
    atomic_manifest(out/'batch-report.json',result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',required=True);p.add_argument('--mask-report',required=True);p.add_argument('--output',required=True);p.add_argument('--revision',required=True);p.add_argument('--axes',required=True,type=json.loads);p.add_argument('--model',default='facebook/sapiens2-pointmap-1b');p.add_argument('--case',action='append',default=[]);a=p.parse_args()
    r=run(a.repo,a.mask_report,a.output,a.revision,a.axes,model=a.model,cases=a.case); print('Report:',Path(a.output)/'batch-report.json');return 0 if r['status']=='diagnostic_complete' else 1

if __name__=='__main__':raise SystemExit(main())

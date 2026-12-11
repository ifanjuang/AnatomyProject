"""Read-only qualification of Sapiens-first visible anatomy on an existing job.

Inputs are explicitly supplied artifacts; no model downloads or changes to the
producer. A rejected camera is an informative outcome, not a reason to bypass
reprojection. No candidate geometry is published.
"""
import argparse
import json
from pathlib import Path
from audit_pointmap_camera import audit
from audit_anatomy_detail import run as anatomy
from camera_contract import intrinsics
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from native_reference import verify
from sapiens_guidance import prepare


def run(job,raw,output,*,normals=None,device='cpu'):
    job,raw,out=map(lambda p:Path(p).resolve(),(job,raw,output))
    if out==job or out.is_relative_to(job) or out.exists():raise ValueError('new report directory outside producer job required')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta['kind']!='image' or len(meta['frames'])!=1 or float(meta.get('metric_scale',1))!=1:raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name'];r=verify(job,frame)
    image=job/'cache'/f'{frame}.png';focal=r['focal_px'];K=intrinsics(focal,tuple(r['image_hw']))
    raw_sha=digest(raw);normal_sha=digest(normals) if normals is not None else None
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.anatomy_qualification/1',status='incomplete',job=str(job),frame=frame,source_sha256=raw_sha,normal_sha256=normal_sha,reference_K=K.tolist(),metric_validated=False,independent_view_validated=False,geometry_published=False)
    try:
        camera=audit(raw,image,focal);atomic_manifest(out/'camera.json',camera)
        report['camera_report']='camera.json'
        if not camera['reprojection']['accepted']:
            report['status']='camera_rejected';return report
        prepared=out/'prepared.npz';prepare(raw,image,prepared,reference_K=K,device=device)
        report['prepared_sha256']=digest(prepared)
        # First ablation must always exclude normals, even if embedded.
        first=anatomy(job,prepared,out/'anatomy',device=device,use_embedded_normals=False)
        report['anatomy']=dict(path='anatomy/report.json',status=first['status'],normal_gate=first['normal_gate'])
        if normals is not None:
            second=anatomy(job,prepared,out/'anatomy_external_normals',device=device,normals=normals)
            report['anatomy_external_normals']=dict(path='anatomy_external_normals/report.json',status=second['status'],normal_gate=second['normal_gate'])
        if digest(raw)!=raw_sha or (normals is not None and digest(normals)!=normal_sha):raise ValueError('qualification inputs changed')
        report['status']='diagnostic_complete';return report
    except Exception as exc:
        report['status']='failed';report['error']=str(exc);raise
    finally:atomic_manifest(out/'report.json',report)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job');p.add_argument('raw');p.add_argument('--output',required=True);p.add_argument('--normals');p.add_argument('--device',choices=('cpu','cuda'),default='cpu');a=p.parse_args();print(json.dumps(run(a.job,a.raw,a.output,normals=a.normals,device=a.device),indent=2,allow_nan=False))

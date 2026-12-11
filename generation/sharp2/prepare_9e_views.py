"""Prepare one sealed still-image context per explicitly selected inventory view.
Reuse only exact native RGB/camera policy matches; optional R0 uses existing engine.
No cross-view fit, no automatic identity recognition, no changes to producer assets.
"""
import argparse
import json
import math
import re
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image
from media_io import upright_rgb
from metric_integrity import digest
from hd_context import prepare,load
from qualify_real_binding import require,read_json,write_json,new_output

ROOT=Path(__file__).resolve().parent


def verify_job_image(job,image,*,auto_policy=True,focal_px=None):
    job=Path(job).resolve(strict=True);image=Path(image).resolve(strict=True);a=read_json(job/'animation.json')
    require(a.get('kind')=='image' and len(a.get('frames',[]))==1 and float(a.get('metric_scale',1))==1.,'expected single unscaled still job')
    m=a['frames'][0];f=m['name'];c=m['camera_context'];req=c.get('request',{})
    if focal_px is not None:
        require(math.isfinite(focal_px) and focal_px>0,'invalid fixed focal')
        require(c['focal_source']=='metadata' or c['focal_source'].startswith('manual_'),'fixed focal requires calibrated camera policy')
        require(math.isclose(float(c['native_intrinsics_assumed'][0][0]),focal_px,rel_tol=1e-5,abs_tol=.001),'native focal differs from fixed focal')
    elif auto_policy:require(req.get('ignore_focal_metadata') is True and float(req.get('value',-1))==0 and c['focal_source']=='dp2_estimated','different camera policy')
    require(c.get('lens_mode')=='corrected','rectified Brown camera needs explicit external replay')
    cache=job/'cache';native=cache/(f+'.native.png') if c['native_hw']!=c['processed_hw'] else cache/(f+'.png')
    with Image.open(image) as im:rgb=upright_rgb(im)
    with Image.open(native) as im:ref=np.asarray(im.convert('RGB'))
    require(np.array_equal(rgb,ref),'cached native RGB differs from current source image')
    return dict(job=str(job),frame=f,source_native_rgb_sha256=digest(native),camera_request=req,focal_source=c['focal_source'])


def r0_command(image,folder,focal_px=None):
    cmd=[sys.executable,'-X','faulthandler','-u',str(ROOT/'engine.py'),str(image),'--quality','enhanced','--model','s','--max-mp','1','--formats','PLY,NPZ,RGB','--grade-profile','bounded','--save-native-reference','--ignore-focal-metadata','--output',str(folder/'jobs')]
    if focal_px is not None:
        require(math.isfinite(focal_px) and focal_px>0,'invalid fixed focal')
        cmd+=['--focal',str(focal_px),'--focal-unit','px']
    return cmd


def engine_r0(image,folder,focal_px=None):
    from worker_runtime import worker_env
    cmd=r0_command(image,folder,focal_px)
    result=None
    with (folder/'r0.log').open('x',encoding='utf-8') as log:
        with subprocess.Popen(cmd,cwd=ROOT,env=worker_env(ROOT),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace') as proc:
            for line in proc.stdout:
                print(line,end='',flush=True);log.write(line);log.flush()
                if line.startswith('SHARP2_RESULT='):result=line.split('=',1)[1].strip()
            code=proc.wait()
    require(code==0 and result,'R0 failed; see r0.log')
    job=Path(result).resolve(strict=True);require(job.is_relative_to(folder/'jobs'),'unexpected R0 output path');return job


def run(inventory,groups,output,*,create_r0=False,explicit_jobs=None,max_mp=4.,fixed_focals=None):
    inv=Path(inventory).resolve(strict=True);ih=digest(inv);r=read_json(inv);require(r['schema']=='sharp2.9e.inventory/1','invalid inventory')
    rows=[v for v in r['views'] if v['group'] in groups and not v['duplicate_of']];require(rows and set(groups)=={v['group'] for v in rows},'missing selected groups')
    require(len({v['id'] for v in rows})==len(rows) and all(re.fullmatch(r'[A-Za-z0-9_-]+',v['id']) for v in rows),'invalid or duplicate inventory view ID')
    explicit_jobs=explicit_jobs or {};require(set(explicit_jobs)<={v['id'] for v in rows},'unknown explicit job view')
    fixed_focals=fixed_focals or {};require(set(fixed_focals)<={v['id'] for v in rows},'unknown fixed focal view')
    require(all(math.isfinite(f) and f>0 for f in fixed_focals.values()),'invalid fixed focal')
    out=new_output(output,[ROOT,*[Path(v['image']).parent for v in rows]]);report=dict(schema='sharp2.9e.prepared_views/1',inventory_sha256=ih,groups=groups,views={},F_ready=False)
    for v in rows:
        folder=out/v['id'];folder.mkdir();q=dict(image=v['image'],source_sha256=v['sha256'],status='running',rejected_jobs=[]);report['views'][v['id']]=q
        focal_px=fixed_focals.get(v['id']);q['requested_fixed_native_focal_px']=focal_px
        try:
            image=Path(v['image']).resolve(strict=True);require(digest(image)==v['sha256'],'image changed since inventory')
            job=None
            if v['id'] in explicit_jobs:
                job=Path(explicit_jobs[v['id']]).resolve(strict=True);verify_job_image(job,image,auto_policy=False,focal_px=focal_px)
            else:
                candidates=[]
                for j in r['jobs']:
                    if v['id'] not in j['views'] or not j['native_reference'] or not j['cache_seal']:continue
                    try:
                        verify_job_image(j['path'],image,focal_px=focal_px);candidates.append(Path(j['path']).resolve())
                    except Exception as e:q['rejected_jobs'].append({'path':j['path'],'error':str(e)})
                candidates=list(dict.fromkeys(candidates))
                if len(candidates)>1:
                    q.update(status='ambiguous_existing_jobs',candidates=list(map(str,candidates)));continue
                if candidates:job=candidates[0]
                elif create_r0:job=engine_r0(image,folder,focal_px)
                else:q.update(status='no_reusable_job');continue
            q.update(verify_job_image(job,image,auto_policy=v['id'] not in explicit_jobs,focal_px=focal_px))
            ctx=folder/'context';report_ctx=prepare(job,ctx,max_mp);_,rgb,K=load(ctx)
            if focal_px is not None:require(math.isclose(float(report_ctx['native_K'][0][0]),focal_px,rel_tol=1e-5,abs_tol=.001),'sealed native focal differs from fixed focal')
            require(digest(image)==v['sha256'],'source changed during preparation')
            q.update(status='context_ready',context=str(ctx),context_sha256=digest(ctx/'context.json'),rgb_sha256=digest(rgb),K=K.tolist(),target_hw=report_ctx['target_hw'],metric_validated=False)
        except Exception as e:q.update(status='failed',error=str(e))
        finally:print(v['id'],q['status'],q.get('error',''),flush=True)
    require(digest(inv)==ih,'inventory changed');report['status']='contexts_ready' if all(q['status']=='context_ready' for q in report['views'].values()) else 'partial_or_blocked'
    write_json(out/'prepared-views.json',report);return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inventory');p.add_argument('--group',action='append',required=True);p.add_argument('--output',required=True);p.add_argument('--create-r0',action='store_true');p.add_argument('--job',nargs=2,action='append',default=[],metavar=('VIEW_ID','JOB'));p.add_argument('--max-mp',type=float,default=4.);p.add_argument('--focal-px',nargs=2,action='append',default=[],metavar=('VIEW_ID','NATIVE_PX'),help='Explicitly lock native upright raster focal for this view');a=p.parse_args()
    require(len(dict(a.job))==len(a.job),'duplicate explicit job ID');require(len(dict(a.focal_px))==len(a.focal_px),'duplicate fixed focal ID');r=run(a.inventory,a.group,a.output,create_r0=a.create_r0,explicit_jobs=dict(a.job),max_mp=a.max_mp,fixed_focals={k:float(v) for k,v in a.focal_px});print('Report:',Path(a.output)/'prepared-views.json');return 0 if r['status']=='contexts_ready' else 1

if __name__=='__main__':raise SystemExit(main())

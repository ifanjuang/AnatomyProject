"""Controlled still-photo benchmark. No package installation or native scene mutation."""
import argparse
import json
import math
import subprocess
import sys
import time
import uuid
from pathlib import Path
from camera import focal_metadata
from ply_audit import audit
from depth_report import report as depth_report

ROOT = Path(__file__).resolve().parent


def select_focal(meta, manual=0, equivalent=0):
    if manual:
        f, source = manual, 'manual native pixels'
    elif meta['focal_px'] > 0:
        f, source = meta['focal_px'], meta['source']
    elif equivalent:
        f = equivalent * math.hypot(meta['width'], meta['height']) / math.hypot(36, 24)
        source = 'explicit 35mm-equivalent approximation'
    else:
        raise ValueError('EXIF has no usable focal calibration; supply --focal-px or --equivalent-mm (not the physical lens focal length).')
    if not math.isfinite(f) or f <= 0:
        raise ValueError('Invalid native focal length')
    return f, source


def commands(image, root, focal, model, mp, budget):
    common = [sys.executable, '-u', str(ROOT/'engine.py'), str(image), '--output', str(root),
              '--focal', str(focal), '--model', model, '--max-mp', str(mp), '--point-budget', str(budget),
              '--near=0', '--far=0', '--background=off', '--lens-mode=corrected']
    return [('adaptive', common + ['--quality=direct','--sampling=adaptive','--formats=PLY,NPZ,RGB']),
            ('surface', common + ['--quality=direct','--sampling=surface','--formats=PLY']),
            ('bounded', common + ['--quality=enhanced','--grade-profile=bounded','--formats=PLY']),
            ('original', common + ['--quality=original','--formats=PLY,RGB'])]


def execute(cmd, log):
    start = time.perf_counter(); job = None
    with log.open('w', encoding='utf-8') as fp:
        with subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding='utf-8', errors='replace') as p:
            for line in p.stdout:
                print(line, end='', flush=True); fp.write(line)
                if line.startswith('SHARP2_RESULT='):
                    job = line.split('=', 1)[1].strip()
            code = p.wait()
    return dict(exit_code=code, seconds=time.perf_counter()-start, job=job)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('image',type=Path); p.add_argument('--max-mp',type=float,default=4)
    p.add_argument('--model',choices=['s','b','l','h'],default='l')
    p.add_argument('--budget',type=int,default=2500000)
    p.add_argument('--focal-px',type=float,default=0);p.add_argument('--equivalent-mm',type=float,default=0)
    p.add_argument('--refine',action='store_true');p.add_argument('--render-mp',type=float,default=1)
    a=p.parse_args(); image=a.image.resolve(strict=True)
    if a.budget<1 or not all(math.isfinite(x) and x>=0 for x in (a.max_mp,a.render_mp,a.focal_px,a.equivalent_mm)):
        p.error('Invalid budget, resolution or focal')
    meta=focal_metadata(image); focal,source=select_focal(meta,a.focal_px,a.equivalent_mm)
    root=image.parent/(image.stem+'_Sharp2_benchmark')/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);root.mkdir(parents=True)
    summary={'image':str(image),'camera':meta,'common_native_focal_px':focal,'focal_source':source,
             'max_mp':a.max_mp,'depth_model':a.model,'budget':a.budget,'results':{}}
    out=root/'benchmark.json'
    def save(): out.write_text(json.dumps(summary,indent=2,allow_nan=False),encoding='utf-8')
    save(); cache=None
    for label,cmd in commands(image,root,focal,a.model,a.max_mp,a.budget):
        if label in ('surface','bounded'):
            if cache is None:
                summary['results'][label]={'status':'skipped: no valid shared cache'};save();continue
            cmd+=['--resume-depth',cache]
        print('\n=== '+label+' ===',flush=True)
        r=execute(cmd,root/(label+'.log'));summary['results'][label]=r
        try:
            if r['exit_code'] or not r['job']: raise RuntimeError('No completed job')
            job=Path(r['job']);r['ply']=audit(job/'PLY'/'000000.ply')
            if label!='original':r['depth']=depth_report(job)
            if r['ply']['status']!='passed': raise RuntimeError('PLY audit failed')
            r['status']='passed'
            if label=='adaptive':cache=r['job']
        except Exception as e:r.update(status='failed',error=str(e))
        save()
    if a.refine:
        surface=summary['results'].get('surface',{})
        if surface.get('status')=='passed':
            probe=execute([sys.executable,'-u',str(ROOT/'gsplat_probe.py')],root/'gsplat.log')
            summary['gsplat']=probe;save()
            if probe['exit_code']==0:
                r=execute([sys.executable,'-u',str(ROOT/'refine_surface.py'),surface['job'],'--mode','coverage','--steps','12','--max-mp',str(a.render_mp)],root/'refine.log')
                status=Path(surface['job'])/'hd_refinement.json'
                if status.exists():r['report']=json.loads(status.read_text(encoding='utf-8'))
                summary['refinement']=r
        else:summary['refinement']={'status':'skipped: surface reconstruction failed'}
    save();print('Benchmark report: '+str(out),flush=True)
    bad=any(r.get('status')!='passed' for r in summary['results'].values())
    if a.refine: bad=bad or summary.get('gsplat',{}).get('exit_code')!=0 or summary.get('refinement',{}).get('exit_code')!=0
    return int(bad)

if __name__=='__main__':sys.exit(main())

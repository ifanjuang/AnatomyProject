"""Compare adaptive and surface Direct GS on one sealed still-image cache.
Uses the same calibrated depth, source, point budget and camera for both.
No CUDA or model inference; no modification to the source job or prior PLY.
"""
import argparse,json,subprocess,sys,uuid,time
from pathlib import Path
from compare_cached import commands
from ply_audit import audit
from depth_report import report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--budget',type=int,default=2500000);a=p.parse_args()
    if a.budget<1: p.error('Positive budget required')
    job=a.job.resolve();base=commands(job)[0];root=job/'surface_comparisons'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);root.mkdir(parents=True)
    results={}
    for mode in ('adaptive','surface'):
        print('\n=== '+mode+' ===',flush=True)
        cmd=base+['--sampling='+mode,'--point-budget='+str(a.budget),'--output',str(root)]
        start=time.perf_counter(); result=None
        with (root/(mode+'.log')).open('w',encoding='utf-8') as log:
            with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace') as proc:
                for line in proc.stdout:
                    print(line,end='',flush=True);log.write(line)
                    if line.startswith('SHARP2_RESULT='): result=Path(line.split('=',1)[1].strip())
                code=proc.wait()
        entry={'exit_code':code,'seconds':time.perf_counter()-start,'job':str(result) if result else None}
        if code==0 and result:
            try:
                entry['ply']=audit(result/'PLY'/'000000.ply');entry['depth']=report(result)
            except Exception as e:entry['error']=str(e)
        results[mode]=entry
    path=root/'comparison.json';path.write_text(json.dumps(results,indent=2,allow_nan=False),encoding='utf-8');print('Comparison report: '+str(path),flush=True)
    return int(any(r['exit_code'] or r.get('ply',{}).get('status')!='passed' or 'depth' not in r for r in results.values()))
if __name__=='__main__':sys.exit(main())

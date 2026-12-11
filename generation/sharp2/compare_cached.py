"""Compare Direct and Bounded using the exact same sealed image-depth cache."""
import argparse,json,subprocess,sys
from pathlib import Path
from depth_report import report

def commands(job):
    job=Path(job).resolve()
    sig=json.loads((job/'cache'/'depth_manifest.json').read_text(encoding='utf-8-sig'))['signature']
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8-sig'))
    if len(sig['source'])!=1 or meta.get('kind')!='image':
        raise ValueError('Comparison supports one completed still image only')
    source=sig['source'][0][0]
    base=[sys.executable,'-u',str(Path(__file__).with_name('engine.py')),source,'--resume-depth',str(job),'--near=0','--far=0','--background=off','--formats=PLY','--refine=0','--metric-scale='+str(meta.get('metric_scale',1))]
    for key in ('start','end','step','focal','model','precision','temporal','window','overlap','max_mp','lens_mode','distortion'):
        if sig[key] is not None:base.append('--'+key.replace('_','-')+'='+str(sig[key]))
    return [base+['--quality=direct'],base+['--quality=enhanced','--grade-profile=bounded']]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);a=p.parse_args()
    results={}
    for label,cmd in zip(('direct','bounded'),commands(a.job)):
        print('\n=== '+label+' ===',flush=True)
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
        result=None; created=None
        for line in proc.stdout:
            print(line,end='',flush=True)
            if line.startswith('SHARP2_JOB='):created=line.split('=',1)[1].strip()
            if line.startswith('SHARP2_RESULT='):result=line.split('=',1)[1].strip()
        code=proc.wait()
        results[label]={'exit_code':code,'job':created}
        if code==0 and result:results[label]['report']=report(result)
    path=a.job/'comparison_direct_bounded.json';path.write_text(json.dumps(results,indent=2,allow_nan=False),encoding='utf-8');print('Comparison report: '+str(path))
    return int(any(r['exit_code'] or 'report' not in r for r in results.values()))
if __name__=='__main__':sys.exit(main())

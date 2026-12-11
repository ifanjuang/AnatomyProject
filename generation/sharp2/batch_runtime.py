"""Sequential independent-view batch. No pose inference or fusion."""
import argparse,json,subprocess,sys,time,hashlib,os,uuid
from pathlib import Path
from multiview import load_views

def digest(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def run(manifest,output,options=(),runner=subprocess.run):
    views=load_views(manifest); root=Path(output).resolve(); root=root/("batch-"+uuid.uuid4().hex); root.mkdir(parents=True,exist_ok=False)
    forbidden={'--output','--phase','--job-dir','--resume-depth','--focal','--subject-mask'}
    if any(x.split('=')[0] in forbidden for x in options): raise ValueError('Batch controls output, focal and per-view isolation; global subject masks unsupported')
    report=[]
    for i,v in enumerate(views):
        image=v['image']; start=time.perf_counter(); job=root/f'view-{i:04d}'; job.mkdir(exist_ok=True)
        cmd=[sys.executable,str(Path(__file__).with_name('engine.py')),str(image),*options,'--focal',str(v['focal_px']),'--output',str(job)]
        record={'image':str(image),'sha256':digest(image),'camera_to_world':v['camera_to_world'].tolist(),'focal_px':v['focal_px'],'output':str(job),'options':list(options)}
        try: record['exit_code']=runner(cmd).returncode
        except OSError as e: record.update(exit_code=-1,error=str(e))
        record['elapsed_seconds']=time.perf_counter()-start; report.append(record)
        tmp=root/'batch-report.json.partial'; tmp.write_text(json.dumps(report,indent=2),encoding='utf-8'); os.replace(tmp,root/'batch-report.json')
        if record['exit_code']: break
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('manifest'); p.add_argument('output'); p.add_argument('options',nargs=argparse.REMAINDER); a=p.parse_args(); r=run(a.manifest,a.output,a.options[1:] if a.options[:1]==['--'] else a.options); sys.exit(1 if any(x['exit_code'] for x in r) else 0)

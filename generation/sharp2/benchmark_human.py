"""Compare independent candidates from a sealed DP2 cache; no promotion."""
import argparse, sys, json
from pathlib import Path
from benchmark_photo import execute
from metric_integrity import digest
from ply_audit import audit
from metric_artifacts import atomic_manifest

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('cache',type=Path); p.add_argument('guidance',type=Path); p.add_argument('output',type=Path); p.add_argument('--pointmap',action='store_true'); p.add_argument('--screened',action='store_true'); p.add_argument('--transactions',action='store_true',help='Also compare all three Enhanced transaction modes'); p.add_argument('--fusion-preset',default='balanced'); a=p.parse_args()
    cache=a.cache.resolve(); guidance=a.guidance.resolve(); out=a.output.resolve()
    manifest=json.loads((cache/'cache/depth_manifest.json').read_text()); sig=manifest['signature']; source=sig['source'][0][0]
    if len(manifest['frames'])!=1 or len(sig['source'])!=1: raise ValueError('single still required')
    out.mkdir(parents=True,exist_ok=False)
    common=[sys.executable,'-u',str(Path(__file__).with_name('engine.py')),source,'--output',str(out),'--quality=enhanced','--formats=PLY','--resume-depth',str(cache)]
    # Cache schema fields are not CLI flags. Forward only known depth options.
    for k in ('start','end','step','focal','focal_unit','sensor_width_mm','model','precision','temporal','window','overlap','max_mp','lens_mode','distortion'):
        v=sig.get(k)
        if v is not None: common.append('--'+k.replace('_','-')+'='+str(v))
    report={'guidance_sha256':digest(guidance),'cache_manifest_sha256':digest(cache/'cache/depth_manifest.json'),'results':{},'independent_render_validation_required':True}
    for label in ('original','baseline','grade','ray','multiband','multiband-guarded')+(('screened-guarded',) if a.screened else ())+(('ray-transaction','ray-hybrid-transaction','ray-hybrid-torch-transaction') if a.transactions else ()):
        cmd=common.copy()
        if label=='original':
            frame=manifest['frames'][0]; cmd=[sys.executable,'-u',str(Path(__file__).with_name('engine.py')),str(cache/'cache'/(frame['name']+'.png')),'--output',str(out),'--quality=original','--formats=PLY','--focal',str(frame['focal_px'])]
        elif label!='baseline':
            cmd += ['--human-pointmap' if a.pointmap else '--human-guidance',str(guidance),'--human-method',label if label in ('grade','ray') or label.endswith('-transaction') else 'grade']
            if label.startswith('multiband'): cmd += ['--human-fusion',label]
            if label=='screened-guarded' or label.endswith('-transaction'): cmd += ['--human-fusion','screened-guarded','--fusion-preset',a.fusion_preset]
        r=execute(cmd,out/(label+'.log'))
        if r['exit_code']==0 and r['job']:
            try:
                r['audit']=audit(Path(r['job'])/'PLY'/(('000000' if label=='original' else manifest['frames'][0]['name'])+'.ply'))
                human_report=Path(r['job'])/'human/report.json'
                if human_report.exists():r['human_report']=json.loads(human_report.read_text())
            except Exception as e: r['audit_error']=str(e)
        report['results'][label]=r; atomic_manifest(out/'benchmark.json',report)
    return int(any(r.get('audit',{}).get('status')!='passed' for r in report['results'].values()))
if __name__=='__main__': sys.exit(main())

"""Reproducible, sequential 7G still-image qualification; no dependency changes.

Each original image gets its own sealed R0 job. Existing jobs may be reused
explicitly. Optional source arrays are validated against the exact cached RGB
and camera by native_spatial, never silently remapped to another photograph.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import uuid
from camera import focal_metadata
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from worker_runtime import worker_env,worker_profile

ROOT=Path(__file__).resolve().parent
DEFAULT_CASES=[
    dict(id='subject_a_portrait_a',image=r'Q:\Inputs\SubjectA\portrait_a.jpg',camera_policy='metadata'),
    dict(id='subject_b_portrait_b_crop',image=r'Q:\Inputs\SubjectB\portrait_b_crop.jpg',camera_policy='crop'),
    dict(id='composite_crop',image=r'Q:\Inputs\composite_example.png',camera_policy='crop'),
]


def camera_args(case,metadata):
    policy=case.get('camera_policy','metadata')
    if policy not in ('metadata','crop'):raise ValueError('unknown camera policy')
    focal=case.get('focal',0)
    if not isinstance(focal,(float,int)) or isinstance(focal,bool) or not math.isfinite(focal) or focal<0:raise ValueError('invalid manual focal')
    unit=case.get('focal_unit','px');sensor=case.get('sensor_width_mm')
    from camera_resolver import resolve_focal
    ignore=case.get('ignore_focal_metadata',False)
    if type(ignore) is not bool:raise ValueError('ignore_focal_metadata must be boolean')
    resolved,source=resolve_focal((metadata['height'],metadata['width']),focal,unit,sensor,None if ignore else (metadata['focal_px'] or None))
    if policy=='crop' and not focal and metadata['focal_px'] and not ignore:
        raise ValueError('cropped image has focal metadata of unknown validity; provide a focal or HFOV for the current crop')
    args=[]
    if focal:
        args=['--focal',str(focal),'--focal-unit',unit]
        if sensor is not None:args+=['--sensor-width-mm',str(sensor)]
    if ignore:args.append('--ignore-focal-metadata')
    return args,dict(policy=policy,requested_source=source,requested_focal_px=resolved,ignore_focal_metadata=ignore,
        principal_point_assumed_centered=True,metric_validated=False,
        warning='crop or composite may violate centered pinhole assumption' if policy=='crop' else None)


def case_args(case,job,output,pixels,detail_pixels,*,coherent=True):
    args=['native_spatial.py',str(job),'--output',str(output),'--transport','--regional',
          '--regional-perspective','--perspective-preset','vr','--perspective-max-pixels',str(pixels),
          '--perspective-detail-pixels',str(detail_pixels),'--perspective-attribution']
    if coherent:args.append('--coherent')
    for key,option in [('subject_mask','--subject-mask'),('sapiens','--sapiens'),('moge','--moge')]:
        if case.get(key):args.extend((option,str(Path(case[key]).resolve(strict=True))))
    return args


def resolve_case_image(case):
    primary=Path(case['image'])
    if primary.is_file():return primary.resolve(strict=True)
    alternatives=case.get('image_alternatives',[])
    if not isinstance(alternatives,list) or any(not isinstance(p,str) for p in alternatives):raise ValueError('Invalid explicit image alternatives')
    paths={Path(p).resolve(strict=True) for p in alternatives if Path(p).is_file()}
    if len(paths)>1:raise ValueError('Ambiguous explicit image alternatives')
    if len(paths)==1:return paths.pop()
    return primary.resolve(strict=True)


def validate_cases(cases):
    import re
    if not isinstance(cases,list) or not cases:raise ValueError('expected nonempty cases list')
    ids=set()
    for c in cases:
        name=c.get('id')
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',name) or name in ids:raise ValueError('invalid or duplicate case id')
        if not c.get('image'):raise ValueError('missing input path')
        ids.add(name)


def run(cases,output,*,pixels=1_000_000,detail_pixels=3_000_000,compare_legacy=False,full_suite=False):
    validate_cases(cases)
    from perspective_audit import view_plan,MAX_RASTER_PIXELS
    view_plan(max_pixels=pixels)
    if not 0<=detail_pixels<=MAX_RASTER_PIXELS:raise ValueError('invalid detail budget')
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    env=worker_env(ROOT);env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
    report=dict(schema='sharp2.qualify_7g/1',status='running',profile=worker_profile(ROOT,env),python=sys.version,
        executable=sys.executable,perspective_max_pixels=pixels,perspective_detail_pixels=detail_pixels,cases={},checks={},
        metric_validated=False,independent_view_validated=False)
    def save():atomic_manifest(out/'report.json',report)
    def stage(folder,checks,name,args):
        log=folder/(name+'.log');start=time.perf_counter();job=None
        with log.open('x',encoding='utf-8') as fp:
            with subprocess.Popen([sys.executable,'-X','faulthandler','-u',*args],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace') as proc:
                for line in proc.stdout:
                    print(line,end='',flush=True);fp.write(line);fp.flush()
                    if line.startswith('SHARP2_RESULT='):job=line.split('=',1)[1].strip()
                code=proc.wait()
        checks[name]=dict(exit_code=code,seconds=time.perf_counter()-start,log=str(log.relative_to(out)));save()
        if code:raise RuntimeError(f'{name} failed ({code}): {log}')
        return job
    try:
        stage(out,report['checks'],'00-raster',['gsplat_probe.py'])
        from qualify_multisource import TARGETS
        stage(out,report['checks'],'01-tests',['-m','pytest','-q','-rs',*([] if full_suite else TARGETS)])
        # GPU qualification cannot silently pass when required tests skip.
        import xml.etree.ElementTree as ET
        xml=out/'01-cuda-parity.xml'
        stage(out,report['checks'],'01-cuda-parity',['-m','pytest','-q','-rs',f'--junitxml={xml}',
            'test_geometry_evidence.py::test_multisource_cuda_parity',
            'test_hybrid_transport_torch.py::test_transport_parity_and_chunk[cuda]',
            'test_perspective_audit.py::test_cuda_orbit_probe'])
        tests=ET.parse(xml).findall('.//testcase')
        if len(tests)!=3 or any(t.find(tag) is not None for t in tests for tag in ('skipped','failure','error')):
            raise RuntimeError('Required CUDA tests must actually pass')
        for c in cases:
            name=c['id'];folder=out/name;folder.mkdir();r=dict(status='running',checks={});report['cases'][name]=r;save()
            try:
                image=resolve_case_image(c);sha=digest(image);meta=focal_metadata(image);args,cam=camera_args(c,meta)
                r.update(image=str(image),image_sha256=sha,metadata=meta,camera_request=cam)
                if c.get('job'):
                    job=Path(c['job']).resolve(strict=True)
                else:
                    result=stage(folder,r['checks'],'02-r0',['engine.py',str(image),'--quality','enhanced','--model','s','--max-mp','1','--formats','PLY,NPZ,RGB','--grade-profile','bounded','--save-native-reference','--output',str(folder/'jobs'),*args])
                    if not result:raise RuntimeError('R0 produced no job')
                    job=Path(result).resolve(strict=True)
                animation=json.loads((job/'animation.json').read_text(encoding='utf-8'))
                if len(animation['frames'])!=1 or Path(animation['source']).resolve()!=image:raise ValueError('job source differs from requested still')
                frame=animation['frames'][0];r.update(job=str(job),frame=frame['name'],camera_effective=frame['camera_context'],
                    focal_px=frame['focal_px'],native_focal_px=frame['native_focal_px'],
                    source_cache_sha256=digest(job/'cache'/(frame['name']+'.png')))
                actual_request=frame['camera_context'].get('request',{})
                if bool(actual_request.get('ignore_focal_metadata',False)) != cam['ignore_focal_metadata']:raise ValueError('job focal metadata policy differs from requested policy')
                if cam['requested_focal_px'] is None and frame['camera_context']['focal_source']!='dp2_estimated':raise ValueError('job did not use DP2 automatic focal')
                if cam['requested_focal_px'] is not None and not math.isclose(cam['requested_focal_px'],frame['native_focal_px'],rel_tol=1e-5,abs_tol=.001):raise ValueError('effective camera differs from requested focal')
                stage(folder,r['checks'],'03-seal',['-c',"from pathlib import Path; import sys,json; from native_reference import verify; from refine_surface import reference; j=Path(sys.argv[1]); f=json.loads((j/'animation.json').read_text(encoding='utf-8'))['frames'][0]['name']; reference(j,f,1.,enhanced=True); verify(j,f); print('Sealed native reference verified')",str(job)])
                # Identical sealed job, not a second neural inference.
                for mode in (['legacy','coherent'] if compare_legacy else ['coherent']):
                    dest=folder/mode
                    stage(folder,r['checks'],'04-'+mode,case_args(c,job,dest,pixels,detail_pixels,coherent=mode=='coherent'))
                    detail=json.loads((dest/'report.json').read_text(encoding='utf-8'));d=detail['native_transport']
                    r[mode]=dict(report=str((dest/'report.json').relative_to(out)),status=d['status'],reason=d['reason'],
                        transport_executed=detail['transport_executed'],perspective_audit=d.get('perspective_audit'),geometry_published=detail['geometry_published'])
                if digest(image)!=sha:raise ValueError('original input changed during qualification')
                r['status']='diagnostic_complete'
            except Exception as exc:
                r.update(status='failed',error=str(exc));print(f'{name}: {exc}',flush=True)
            finally:save()
        report['status']='diagnostic_complete' if all(c['status']=='diagnostic_complete' for c in report['cases'].values()) else 'partial_failure'
        return report
    except BaseException as exc:
        report.update(status='failed',error=str(exc));raise
    finally:
        save();print('SHARP2_7G_REPORT='+str(out/'report.json'),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path);p.add_argument('--report-dir',type=Path)
    p.add_argument('--perspective-max-pixels',type=int,default=1_000_000);p.add_argument('--perspective-detail-pixels',type=int,default=3_000_000)
    p.add_argument('--compare-legacy',action='store_true');p.add_argument('--full-suite',action='store_true');a=p.parse_args()
    cases=json.loads(a.manifest.read_text(encoding='utf-8-sig')) if a.manifest else DEFAULT_CASES
    r=run(cases,a.report_dir or ROOT/'validation_reports'/('7g-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]),pixels=a.perspective_max_pixels,detail_pixels=a.perspective_detail_pixels,compare_legacy=a.compare_legacy,full_suite=a.full_suite)
    return 0 if r['status']=='diagnostic_complete' else 1

if __name__=='__main__':raise SystemExit(main())

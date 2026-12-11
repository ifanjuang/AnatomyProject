"""Read-only qualification of the active worker, with optional real R0 inference.
No setup, package update, migration, viewer or automatic model-source selection.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from metric_artifacts import atomic_manifest
from worker_runtime import worker_env,worker_profile

ROOT=Path(__file__).resolve().parent
TARGETS=('test_geometry_evidence.py','test_multisource_job.py','test_moge3_adapter.py',
         'test_enhanced_transaction.py','test_hybrid_transport_torch.py','test_sapiens_guidance.py','test_sharp_metric_grade.py','test_native_reference.py','test_spatial_grade_audit.py','test_native_spatial.py','test_native_transport.py','test_deformation_audit.py','test_jacobian_audit.py','test_perspective_audit.py','test_subject_isolation.py','test_relief_audit.py','test_regional_proposal.py','test_subject_mask.py','test_coherent_transport.py','test_qualify_7g.py','test_perspective_detail.py')


def run(output, *, smoke_image=None, cpu_only=False, full_suite=False, native_transport=False, perspective_audit=False, perspective_preset="vr", perspective_max_angle=None, perspective_extra_views=None, perspective_max_pixels=250000):
    if perspective_audit:
        from perspective_audit import view_plan
        view_plan(perspective_preset,perspective_max_angle,perspective_extra_views,perspective_max_pixels)
        native_transport=True
    if cpu_only and smoke_image:raise ValueError('Real reconstruction requires CUDA')
    if native_transport and not smoke_image:raise ValueError('Native transport qualification requires a smoke image')
    image=Path(smoke_image).resolve(strict=True) if smoke_image else None
    if image is not None and not image.is_file():raise ValueError('Select a still image')
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    env=worker_env(ROOT)
    # The suite needs no external pytest plugins. Avoid third-party teardown hooks.
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
    if cpu_only:env['CUDA_VISIBLE_DEVICES']=''
    report=dict(status='failed',profile=worker_profile(ROOT,env),python=sys.version,executable=sys.executable,
                                    cpu_only=cpu_only,checks={},job=None,native_multisource_inference='not run')
    def stage(name,args):
        start=time.perf_counter(); result=None
        print(f'\n=== {name} ===',flush=True)
        with (out/(name+'.log')).open('x',encoding='utf-8') as fp:
            with subprocess.Popen([sys.executable,'-X','faulthandler','-u',*args],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace') as proc:
                for line in proc.stdout:
                    print(line,end='',flush=True);fp.write(line);fp.flush()
                    if line.startswith('SHARP2_RESULT='):result=line.split('=',1)[1].strip()
                code=proc.wait()
        report['checks'][name]=dict(exit_code=code,seconds=time.perf_counter()-start,log=name+'.log')
        if code:raise RuntimeError(f'{name} failed ({code}); see {out/name}.log')
        return result
    try:
        stage('00-test-deps',['-c',"import importlib.util,sys; assert importlib.util.find_spec('pytest') is not None, 'pytest missing: uv pip install --python '+sys.executable+' pytest' "])
        if image is not None:
            stage('00-r0-deps',['-c',"import sys; assert sys.version_info[:2]==(3,13), 'R0 requires the Python 3.13 Sharp2 worker; run setup.ps1 in a new worker directory'; import torch, torchvision, sharp, sharp_ext, depth_pro_2; from sharp_ext.depth_grade import build_grade_curve; from sharp_metric_grade import predict_metric_grade; print('R0 imports verified')"])
        if not cpu_only:
            stage('01-gpu',['-c',"import torch, json; assert torch.cuda.is_available(), 'CUDA unavailable'; print(json.dumps(dict(torch=torch.__version__,cuda=torch.version.cuda,gpu=torch.cuda.get_device_name(0),memory=torch.cuda.mem_get_info()))); assert (torch.ones(8,device='cuda')*2).sum().item()==16"])
        if not cpu_only:
            # JIT/compiler errors must precede geometric tests in the report.
            stage('04-raster',['gsplat_probe.py'])
        stage('02-tests',['-m','pytest','-q','-rs',*([] if full_suite else TARGETS)])
        if not cpu_only:
            # Run parity explicitly so a GPU test cannot silently go unselected.
            xml=out/'03-cuda-parity.xml'
            stage('03-cuda-parity',['-m','pytest','-q','-rs',f'--junitxml={xml}',
                'test_geometry_evidence.py::test_multisource_cuda_parity',
                'test_hybrid_transport_torch.py::test_transport_parity_and_chunk[cuda]'])
            cases=ET.parse(xml).findall('.//testcase')
            if len(cases)!=2 or any(c.find('skipped') is not None or c.find('failure') is not None or c.find('error') is not None for c in cases):
                raise RuntimeError('Both CUDA parity tests must actually pass; skips are not qualification')
        if image is not None:
            job=stage('05-r0',['engine.py',str(image),'--quality','enhanced','--model','s','--max-mp','1','--formats','PLY,NPZ,RGB','--grade-profile','bounded','--save-native-reference','--output',str(out/'jobs')])
            if not job:raise RuntimeError('No completed baseline result')
            # Real producer contract, not just a successful process exit.
            stage('06-r0-contract',['-c',"from pathlib import Path; import sys,json; from refine_surface import reference; j=Path(sys.argv[1]); m=json.loads((j/'animation.json').read_text(encoding='utf-8')); reference(j,m['frames'][0]['name'],1.,enhanced=True); from native_reference import verify; verify(j,m['frames'][0]['name']); g=json.loads((j/'geometry_checks'/(m['frames'][0]['name']+'.json')).read_text(encoding='utf-8'))['sharp_injection_scale']; assert g['neural_forward_calls']==g['composer_replay_calls']==1, 'Expected one network forward and one composer replay'; print('Verified sealed Enhanced baseline, native reference and single-forward replay')",job])
            report['job']=job
            # Diagnostic comparison only; never promote the grade or similarity PLY.
            stage('07-spatial-audit',['spatial_grade_audit.py',job,'--output',str(out/'spatial_audit'),'--export-scale-only'])
            report['spatial_audit']='spatial_audit/report.json'
            if native_transport:
                stage('08-native-transport',['native_spatial.py',job,'--output',str(out/'native_transport'),'--transport'])
                detail=json.loads((out/'native_transport/report.json').read_text(encoding='utf-8'))
                report['native_transport']={'report':'native_transport/report.json','status':detail['native_transport']['status'],'geometry_published':detail['geometry_published'],'metric_validated':False,'independent_view_validated':False}
            if perspective_audit:
                xml=out/'09-perspective-probe.xml'
                stage('09-perspective-probe',['-m','pytest','-q','-rs',f'--junitxml={xml}','test_perspective_audit.py::test_cuda_orbit_probe'])
                cases=ET.parse(xml).findall('.//testcase')
                if len(cases)!=1 or any(c.find('skipped') is not None or c.find('failure') is not None or c.find('error') is not None for c in cases):
                    raise RuntimeError('Native orbit probe must actually pass')
                args=['perspective_audit.py',str(out/'native_transport'),'--output',str(out/'perspective_audit'),'--preset',perspective_preset,'--max-pixels',str(perspective_max_pixels)]
                if perspective_max_angle is not None:args+=['--max-angle',str(perspective_max_angle)]
                if perspective_extra_views is not None:args+=['--extra-views',str(perspective_extra_views)]
                stage('10-perspective-audit',args)
                detail=json.loads((out/'perspective_audit/report.json').read_text(encoding='utf-8'))
                report['perspective_audit']=dict(report='perspective_audit/report.json',status=detail['status'],sampling=detail['sampling'],independent_view_validated=False)
        report['status']='passed';return report
    except BaseException as exc:
        report['error']=str(exc)
        if report['checks'].get('04-raster',{}).get('exit_code',0)!=0:report['failure_domain']='native_raster_environment_or_contract'
        raise
    finally:
        atomic_manifest(out/'report.json',report)
        print('\nSHARP2_QUALIFICATION_REPORT='+str(out/'report.json'),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--smoke-image',type=Path);p.add_argument('--report-dir',type=Path);p.add_argument('--cpu-only',action='store_true');p.add_argument('--full-suite',action='store_true');p.add_argument('--native-transport',action='store_true');p.add_argument('--perspective-audit',action='store_true');p.add_argument('--perspective-preset',choices=('fast','enhanced','vr','custom'),default='vr');p.add_argument('--perspective-max-angle',type=float);p.add_argument('--perspective-extra-views',type=int);p.add_argument('--perspective-max-pixels',type=int,default=250000);a=p.parse_args()
    run(a.report_dir or ROOT/'validation_reports'/('multisource-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]),smoke_image=a.smoke_image,cpu_only=a.cpu_only,full_suite=a.full_suite,native_transport=a.native_transport,perspective_audit=a.perspective_audit,perspective_preset=a.perspective_preset,perspective_max_angle=a.perspective_max_angle,perspective_extra_views=a.perspective_extra_views,perspective_max_pixels=a.perspective_max_pixels)

if __name__=='__main__':main()

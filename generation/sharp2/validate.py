"""Run reproducible CPU checks and optional real Windows/CUDA smoke tests.
No dependency installation or environment mutation is performed.
"""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from worker_runtime import worker_env

ROOT=Path(__file__).resolve().parent


def run_checked(args,log,env):
    p=subprocess.run([sys.executable,*args],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
    log.write_text(p.stdout,encoding='utf-8'); print(f'{log.name}: exit {p.returncode}',flush=True)
    if p.returncode:raise RuntimeError(f'{log.name} failed; see {log}')
    return p.stdout


def main():
    p=argparse.ArgumentParser();p.add_argument('--smoke-image',type=Path,help='Optional real GPU test of all three reconstruction methods; may download model weights');p.add_argument('--report-dir',type=Path);p.add_argument('--skip-semantic',action='store_true',help='Skip optional Transformers/Diffusers import checks when setup.ps1 -SkipSemantic was used');p.add_argument('--require-enhanced-topology',action='store_true');p.add_argument('--topology-geometry-solver',choices=['gradient','lm'],default='gradient');p.add_argument('--expected-cuda',choices=['12.8','13.2'],default=None);p.add_argument('--require-updated-sharp',action='store_true',help='Require corrected SHARP PLY linear-RGB round trip');a=p.parse_args()
    if a.topology_geometry_solver=='lm' and (not a.require_enhanced_topology or not a.smoke_image):p.error('LM smoke requires --require-enhanced-topology and --smoke-image')
    report=(a.report_dir or ROOT/'validation_reports'/time.strftime('%Y%m%d-%H%M%S')).resolve();report.mkdir(parents=True,exist_ok=False)
    env=worker_env(ROOT)
    from worker_runtime import worker_profile
    expected_cuda=a.expected_cuda or ('13.2' if worker_profile(ROOT,env)=='next' else '12.8')
    result={'python':sys.version,'executable':sys.executable,'base_prefix':sys.base_prefix,'report':str(report),'checks':{},'errors':{}}
    def check(name,args,filename):
        try:
            run_checked(args,report/filename,env)
            result['checks'][name]='passed'
        except Exception as e:
            result['checks'][name]='failed'
            result['errors'][name]=str(e)
    try:
        check('cpu',['-m','pytest','-q',*[str(x) for x in sorted(ROOT.glob('test_*.py'))]],'01-cpu-tests.log')
        checks={'torch':f"import torch, torchvision; print(torch.__version__,torchvision.__version__,torch.version.cuda); assert torch.version.cuda == '{expected_cuda}'; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0),torch.cuda.mem_get_info()); print((torch.ones(4,device='cuda')*2).cpu())",'sharp':"import sharp; from sharp.cli.predict import predict_image; from sharp.utils.gaussians import save_ply; print(sharp.__file__)",'depthpro2':"import depth_pro_2; from depth_pro_2 import create_model_and_transforms; print(depth_pro_2.__file__)",'injection':"from sharp_ext.predict_with_depth import predict_image_with_depth; import inspect; print(inspect.signature(predict_image_with_depth))",'media':"import av, PIL; print(av.__version__, PIL.__version__)",'opencv':"import cv2, numpy; print(cv2.__version__, numpy.__version__)",'openexr':"import OpenEXR; print(OpenEXR.__file__)",'splatreg':"import splatreg; from splatreg.api import register; from splatreg.io import load_ply; print(splatreg.__file__)",'refine_source':"from pathlib import Path; import plyfile; p=Path('sources/REFINE/REFINE_pruning.py'); assert p.is_file(), p; print(p.resolve(), plyfile.__file__)"}
        if expected_cuda=='13.2':
            checks['torchvision_cuda_ops']="import torch, torchvision; assert torch.__version__=='2.15.0+cu132'; assert torchvision.__version__=='0.29.2+cu132'; b=torch.tensor([[0.,0.,1.,1.],[0.,0.,1.,1.]],device='cuda'); s=torch.tensor([.9,.8],device='cuda'); assert torchvision.ops.nms(b,s,.5).tolist()==[0]"
        if not a.skip_semantic:
            checks['semantic']="import transformers,diffusers,accelerate,safetensors,huggingface_hub; from transformers import pipeline; from diffusers import MarigoldNormalsPipeline; print(transformers.__version__,diffusers.__version__,huggingface_hub.__version__)"
        else:
            result['checks']['semantic']='skipped by request'
        for name,code in checks.items():
            check(name,['-c',code],f'02-{name}.log')
        check('dependency_inventory',[str(ROOT/'audit_dependencies.py'),'--output',str(report/'dependency_inventory.json')],'02-dependency-inventory.log')
        if a.require_updated_sharp:
            check('sharp_color_roundtrip',[str(ROOT/'native_contract_probe.py'),'sharp'],'02-sharp-color-roundtrip.log')
        if not a.skip_semantic:
            check('sapiens_processor',[str(ROOT/'native_contract_probe.py'),'sapiens'],'02-sapiens-processor.log')
        if result['errors']:
            if a.smoke_image: result['checks']['smoke']='skipped: prerequisite checks failed'
            raise RuntimeError('Failed checks: '+', '.join(result['errors']))
        if a.smoke_image:
            image=a.smoke_image.resolve(strict=True); output=report/'reconstruction'; previous=None
            for method in ('enhanced','direct','original'):
                args=[str(ROOT/'engine.py'),str(image),'--output',str(output),'--quality',method,'--model','s','--max-mp','1','--point-budget','300000','--formats','PLY,RGB' if method=='original' else 'PLY,NPZ,RGB']
                if method=='direct':args+=['--resume-depth',str(previous)]
                if method=='enhanced' and a.require_enhanced_topology:args+=['--enhanced-topology','--topology-groups','1','--topology-max-new','3','--topology-max-mp','0.25','--topology-geometry-solver',a.topology_geometry_solver]
                log=run_checked(args,report/f'03-{method}.log',env)
                job=Path(next(x.split('=',1)[1] for x in log.splitlines() if x.startswith('SHARP2_RESULT=')))
                if not (job/'animation.json').is_file() or not any((job/'PLY').glob('*.ply')):raise RuntimeError(f'Missing {method} exports')
                if method=='enhanced':
                    previous=job
                    if a.require_enhanced_topology:
                        from metric_integrity import digest
                        decision=json.loads((job/'topology_refinement.json').read_text(encoding='utf-8'))
                        assert decision['status'] in ('accepted','rollback') and decision['native_enhanced'], 'Enhanced topology smoke failed'
                        assert digest(job/'PLY/000000.ply')==decision['source_sha256'], 'Enhanced base changed'
                        assert decision.get('geometry_solver','gradient')==a.topology_geometry_solver, 'Enhanced geometry solver mismatch'
                        if a.topology_geometry_solver=='lm':
                            result['checks']['enhanced_lm_probes']=sum(d.get('lm_probe_calls',0) for d in decision.get('geometry_solver_reports',[]))
                            assert result['checks']['enhanced_lm_probes']>0, 'No LM probes exercised: choose a different smoke image'
                        if decision['status']=='accepted':assert digest(decision['output'])==decision['output_sha256'], 'Enhanced candidate digest mismatch'
                        result['checks']['enhanced_topology']=decision['status']
                result['checks'][method]=str(job)
        if a.require_enhanced_topology and not a.smoke_image:result['checks']['enhanced_topology']='not run: no smoke image'
        result['status']='passed';print('Validation completed: '+str(report))
    except Exception as e:
        result['status']='failed';result['error']=str(e);print(str(e),file=sys.stderr)
        raise
    finally:(report/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')

if __name__=='__main__':main()

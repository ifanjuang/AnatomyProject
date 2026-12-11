"""Read-only 9E Pointmap precision pilot: BF16, FP16, FP32; 5B FP32 requires explicit CPU offload. No implicit fallback.
Uses the existing Sharp2 exporter contract, one isolated GPU worker per image.
Camera rejection is not an inference failure. No geometry publication.
"""
import argparse
import importlib.util
import json
import logging
import time
from pathlib import Path
import re
import subprocess
import sys
import numpy as np


def run(repo, mask_report, output, revision, axes, *, model='facebook/sapiens2-pointmap-1b', cases=(), precision='bf16', allow_download=False, cpu_offload=False, execute=subprocess.run):
    repo=Path(repo).resolve(strict=True)
    sys.path.insert(0,str(repo))
    from prepare_9e_evidence import cases as prepared_cases, check_context
    from prepare_9e_binding import sealed_npz
    from metric_integrity import digest
    from metric_artifacts import atomic_manifest
    from audit_pointmap_camera import audit
    from qualify_real_binding import read_json, require
    source=Path(mask_report).resolve(strict=True); out=Path(output).resolve()
    require(re.fullmatch('[a-f0-9]{40}',revision or '') is not None,'full model revision required')
    require(model in {f'facebook/sapiens2-pointmap-{s}' for s in ('0.4b','0.8b','1b','5b')},'unsupported model')
    require(precision in ('bf16','fp16','fp32'),'explicit BF16, FP16 or FP32 precision required')
    require(not cpu_offload or precision=='fp32','CPU offload pilot requires FP32')
    require(not (model.endswith('-5b') and precision=='fp32') or cpu_offload,'5B FP32 requires explicit --cpu-offload')
    if cpu_offload: check_offload()
    axes=np.asarray(axes,dtype=float)
    require(axes.shape==(3,3) and np.isfinite(axes).all() and np.allclose(axes@axes.T,np.eye(3),atol=1e-6),'orthogonal axes hypothesis required')
    source_hash=digest(source); data=read_json(source)
    require(data['schema']=='sharp2.9e.evidence_batch/1' and data['stage']=='mask' and data['execute'] is True,'executed matting batch required')
    manifest=data['prepared']; require(all(digest(v['path'])==v['sha256'] for v in manifest.values()),'prepared manifest changed')
    rows,_=prepared_cases([(k,v['path']) for k,v in manifest.items()])
    selected=list(cases) if cases else list(data['cases'])
    require(bool(selected) and len(set(selected))==len(selected) and set(selected)<=set(data['cases']) and set(selected)<=set(rows),'unknown or duplicate case')
    protected=[repo,source.parent,*[Path(v['path']).resolve().parent for v in manifest.values()]]
    for key in selected:
        row=rows[key];protected.extend(Path(row[k]).resolve() for k in ('job','context'));protected.append(Path(row['image']).resolve().parent)
        protected.append(Path(data['cases'][key]['artifact']).resolve().parent)
    require(not out.exists() and all(not out.is_relative_to(p) for p in protected),'new output outside sources required')
    out.mkdir(parents=True,exist_ok=False)
    result=dict(schema='sharp2.9e.pointmap_batch/1',status='running',model=model,revision=revision,precision=precision,cpu_offload=cpu_offload,axes_hypothesis=axes.tolist(),axes_independently_validated=False,mask_report_sha256=source_hash,cases={},F_ready=False,geometry_published=False,metric_validated=False)
    for index,key in enumerate(selected,1):
        print(f'[{index}/{len(selected)}] Pointmap {key}',flush=True)
        entry={'status':'running'};result['cases'][key]=entry;atomic_manifest(out/'batch-report.json',result)
        try:
            row=rows[key]; prev=data['cases'][key]; ctx,r,image,K=check_context(row)
            require(prev['status']=='evidence_ready' and prev['returncode']==0 and prev['source_sha256']==row['source_sha256'] and Path(prev['context']).resolve()==ctx,'mask case not ready or mismatched')
            mask=Path(prev['artifact']).resolve(strict=True); p,rep=sealed_npz(mask.parent,'sharp2.hd_evidence/1','mask')
            ch=digest(ctx/'context.json'); sha=digest(image); mh=digest(mask)
            require(p.resolve()==mask and mh==prev['artifact_sha256'] and rep['context_sha256']==ch and rep['rgb_sha256']==sha and tuple(rep['target_hw'])==tuple(r['target_hw']),'mask seal mismatch')
            with np.load(mask,allow_pickle=False) as a:
                alpha=a['alpha'];require(str(a['context_sha256'].item())==ch and str(a['image_sha256'].item())==sha and alpha.shape==tuple(r['target_hw']) and np.isfinite(alpha).all() and np.all((alpha>=0)&(alpha<=1)) and np.any(alpha>.8),'invalid matting artifact')
            label,view=key.split(':'); base=out/label/view;base.mkdir(parents=True); raw=base/'pointmap.npz'
            cmd=[sys.executable,'-u',str(Path(__file__).resolve()),'export-worker','--repo',str(repo),'--image',str(image),'--mask',str(mask),'--output',str(raw),'--axes',json.dumps(axes.tolist()),'--model',model,'--revision',revision,'--precision',precision]
            if allow_download:cmd.append('--allow-download')
            if cpu_offload:cmd.append('--cpu-offload')
            entry.update(command=cmd,context=str(ctx),context_sha256=ch,mask_sha256=mh,focal_px=float(K[0,0]))
            proc=execute(cmd,cwd=repo,check=False);entry['returncode']=proc.returncode
            require(proc.returncode==0,'pointmap worker failed')
            check_context(row);require(digest(mask)==mh and digest(source)==source_hash,'input changed')
            with np.load(raw,allow_pickle=False) as a:
                require(str(a['model_id'].item())==model and str(a['model_revision'].item())==revision and str(a['mask_sha256'].item())==mh and np.array_equal(a['axes'],axes) and str(a['image_sha256'].item())==sha,'pointmap provenance mismatch')
            worker_report=read_json(raw.with_suffix('.runtime.json'))
            require(worker_report['artifact_sha256']==digest(raw) and worker_report['precision']==precision and worker_report['model']==model and worker_report['revision']==revision,'worker runtime seal mismatch')
            require(bool(worker_report.get('cpu_offload'))==cpu_offload,'offload runtime mismatch')
            entry['runtime']=worker_report
            report=audit(raw,image,float(K[0,0]));atomic_manifest(base/'camera.json',report)
            entry.update(status='camera_compatible_candidate' if report['reprojection']['accepted'] else 'camera_rejected',artifact=str(raw),artifact_sha256=digest(raw),camera_report=report)
        except Exception as exc:
            entry.update(status='blocked',error=f'{type(exc).__name__}: {exc}')
        print(key,entry['status'],entry.get('error',''),flush=True);atomic_manifest(out/'batch-report.json',result)
        if entry['status']=='blocked':
            print('Stopping after worker or validation failure; no automatic precision fallback.',flush=True)
            break
    require(digest(source)==source_hash and all(digest(v['path'])==v['sha256'] for v in manifest.values()),'source manifests changed')
    states=[x['status'] for x in result['cases'].values()]
    result['status']='partial_or_blocked' if 'blocked' in states else ('camera_rejections' if 'camera_rejected' in states else 'diagnostic_complete')
    atomic_manifest(out/'batch-report.json',result)
    return result


def available_ram():
    if sys.platform=='win32':
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_=[('dwLength',ctypes.c_ulong),('dwMemoryLoad',ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ('ullTotalPhys','ullAvailPhys','ullTotalPageFile','ullAvailPageFile','ullTotalVirtual','ullAvailVirtual','ullAvailExtendedVirtual')]
        state=MemoryStatus();state.dwLength=ctypes.sizeof(state)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
            raise RuntimeError('Cannot measure available system RAM')
        return int(state.ullAvailPhys)
    if Path('/proc/meminfo').is_file():
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemAvailable:'):return int(line.split()[1])*1024
    raise RuntimeError('Cannot measure available system RAM')


def check_offload():
    if importlib.util.find_spec('accelerate') is None:
        raise RuntimeError('CPU offload requires existing accelerate installation; no automatic package changes')
    free=available_ram()
    if free < 32*2**30:
        raise RuntimeError(f'Conservative FP32 offload preflight: {free/2**30:.1f} GiB available RAM; require 32 GiB free')
    return free


def export_worker(argv):
    p=argparse.ArgumentParser(description='Isolated local Pointmap inference')
    for key in ('repo','image','mask','output','model','revision','precision'):
        p.add_argument('--'+key,required=True)
    p.add_argument('--axes',required=True,type=json.loads)
    p.add_argument('--allow-download',action='store_true')
    p.add_argument('--cpu-offload',action='store_true')
    a=p.parse_args(argv)
    sys.path.insert(0,str(Path(a.repo).resolve(strict=True)))
    from sapiens_hf_export import REVIEWED_TRANSFORMERS,export_outputs
    from metric_integrity import digest
    from metric_artifacts import atomic_manifest
    from gpu_budget import configure
    from PIL import Image
    import torch, transformers
    if transformers.__version__ not in REVIEWED_TRANSFORMERS:
        raise RuntimeError('Unreviewed Transformers version; no package upgrade attempted')
    if a.precision not in ('bf16','fp16','fp32') or (a.model.endswith('-5b') and a.precision=='fp32' and not a.cpu_offload) or (a.cpu_offload and a.precision!='fp32'):
        raise ValueError('Unsupported precision for pilot')
    if not torch.cuda.is_available():raise RuntimeError('CUDA required')
    if a.precision=='bf16' and not torch.cuda.is_bf16_supported():raise RuntimeError('BF16 CUDA support required')
    dtype={'bf16':torch.bfloat16,'fp16':torch.float16,'fp32':torch.float32}[a.precision]
    if a.precision=='fp32':
        torch.set_float32_matmul_precision('highest')
        torch.backends.cudnn.allow_tf32=False
    ram_free=check_offload() if a.cpu_offload else None
    from transformers import AutoImageProcessor,AutoModelForPointmapEstimation
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    plan=configure(torch,logging.getLogger(__name__))
    opts=dict(revision=a.revision,local_files_only=not a.allow_download,trust_remote_code=False)
    out=Path(a.output)
    if out.exists() or out.with_suffix('.runtime.json').exists():raise ValueError('New output required')
    image_sha=digest(a.image);mask_sha=digest(a.mask)
    start=time.monotonic()
    print(f'Loading processor: {a.model} {a.revision}',flush=True)
    processor=AutoImageProcessor.from_pretrained(a.model,**opts)
    print(f'Loading model weights in {a.precision} (HF cache; first run may download)',flush=True)
    net=AutoModelForPointmapEstimation.from_pretrained(a.model,dtype=dtype,**opts).eval()
    if net.config.model_type!='sapiens2':raise ValueError('Unexpected model architecture')
    parameter_bytes=sum(v.numel()*v.element_size() for v in net.parameters())
    dtypes=sorted({str(v.dtype) for v in net.parameters() if v.is_floating_point()})
    if a.cpu_offload:
        from accelerate import cpu_offload
        if dtypes!=['torch.float32']:raise RuntimeError('Not all floating parameters are FP32')
        if any(v.device.type!='cpu' for v in net.parameters()):raise RuntimeError('Expected CPU-resident model before offload')
        print(f'FP32 CPU offload: {parameter_bytes/2**30:.2f} GiB parameters; {ram_free/2**30:.1f} GiB initially free RAM',flush=True)
        net=cpu_offload(net,execution_device=torch.device('cuda:0'),offload_buffers=False)
    else:
        if parameter_bytes>=plan['allocator_limit_bytes']:raise RuntimeError('Model parameters alone exceed allocator budget')
        print(f'Moving {parameter_bytes/2**30:.2f} GiB of parameters to CUDA',flush=True)
        net=net.to('cuda')
    with Image.open(a.image) as f: im=f.convert('RGB')
    inputs=processor(im,return_tensors='pt')
    inputs={k:(v.to(device='cuda',dtype=dtype) if v.is_floating_point() else v.to('cuda')) for k,v in inputs.items()}
    print(f'Inference on {tuple(inputs["pixel_values"].shape)}',flush=True)
    with torch.inference_mode(): outputs=net(**inputs)
    torch.cuda.synchronize()
    # Use the same FP32 postprocessing for both model sizes, not a BF16 resize or scale division.
    raw_dtype=str(outputs.pointmaps.dtype)
    if a.precision=='fp32' and (outputs.pointmaps.dtype!=torch.float32 or outputs.scales is None or outputs.scales.dtype!=torch.float32):raise RuntimeError('FP32 trial did not produce FP32 XYZ and scale')
    if outputs.scales is None:raise ValueError('Missing metric scale')
    if not torch.isfinite(outputs.pointmaps).all().item():raise ValueError('Nonfinite raw XYZ; precision trial rejected, no fallback')
    if not torch.isfinite(outputs.scales).all().item() or not (outputs.scales>0).all().item():raise ValueError('Nonpositive or nonfinite raw scale; precision trial rejected')
    outputs.pointmaps=outputs.pointmaps.float()
    outputs.scales=outputs.scales.float()
    if digest(a.image)!=image_sha or digest(a.mask)!=mask_sha:raise ValueError('Input changed')
    print('Official pointmap postprocessing and NPZ export',flush=True)
    export_outputs(processor,outputs,a.image,a.mask,out,a.axes,a.model,a.revision,processor_version=transformers.__version__)
    atomic_manifest(out.with_suffix('.runtime.json'),dict(model=a.model,revision=a.revision,precision=a.precision,cpu_offload=a.cpu_offload,initial_available_ram_bytes=ram_free,
        torch_version=str(torch.__version__),transformers_version=transformers.__version__,parameter_dtypes=dtypes,
        parameter_bytes=parameter_bytes,model_input_hw=list(inputs['pixel_values'].shape[-2:]),raw_output_dtype=raw_dtype,
        postprocess_dtype='torch.float32',raw_all_finite=True,peak_allocated_bytes=torch.cuda.max_memory_allocated(),
        peak_reserved_bytes=torch.cuda.max_memory_reserved(),allocator_budget=plan,elapsed_seconds=time.monotonic()-start,
        artifact_sha256=digest(out)))
    print('Export complete',flush=True)
    return 0


def main():
    if len(sys.argv)>1 and sys.argv[1]=='export-worker':return export_worker(sys.argv[2:])
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('repo','mask-report','output','revision'):p.add_argument('--'+key,required=True)
    p.add_argument('--axes',required=True,type=json.loads);p.add_argument('--model',default='facebook/sapiens2-pointmap-5b')
    p.add_argument('--precision',choices=('bf16','fp16','fp32'),default='bf16');p.add_argument('--case',action='append',default=[])
    p.add_argument('--allow-download',action='store_true');p.add_argument('--cpu-offload',action='store_true');a=p.parse_args()
    r=run(a.repo,a.mask_report,a.output,a.revision,a.axes,model=a.model,cases=a.case,precision=a.precision,allow_download=a.allow_download,cpu_offload=a.cpu_offload)
    print('Report:',Path(a.output)/'batch-report.json')
    # Camera incompatibility is reported and kept for diagnostics, not admitted as geometry.
    return 0 if r['status'] in ('diagnostic_complete','camera_rejections') else 1

if __name__=='__main__':raise SystemExit(main())

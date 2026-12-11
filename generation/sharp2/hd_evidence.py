"""Sequential, independent HD observations. Each invocation loads only one model.
No installation, no PLY mutation. Explicit camera and normals axis convention.
"""
import argparse
import json
import logging
import re
from pathlib import Path
import numpy as np
from PIL import Image
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from source_adapters import as_numpy, dp2_prediction


def normal_arrays(processor, outputs, hw, axes):
    axes=np.asarray(axes,dtype=np.float64)
    if axes.shape!=(3,3) or not np.isfinite(axes).all() or not np.allclose(axes@axes.T,np.eye(3),atol=1e-6): raise ValueError('explicit orthogonal normal axes required')
    raw=tuple(outputs.normals.shape)
    if len(raw)!=4 or raw[:2]!=(1,3): raise ValueError('unexpected raw normal raster')
    post=processor.post_process_normal_estimation(outputs,source_sizes=[hw],target_sizes=[hw])
    n=as_numpy(post[0]['normals'])
    if len(post)!=1 or n.shape!=(3,*hw) or n.dtype.kind!='f': raise ValueError('unexpected postprocessed normals')
    n=(np.moveaxis(n,0,-1)@axes.T).astype(np.float32)
    length=np.linalg.norm(n,axis=-1); valid=np.isfinite(n).all(-1)&(length>.5)&(length<1.5)
    n=np.divide(n,length[...,None],out=np.full_like(n,np.nan),where=valid[...,None])
    return n,raw[-2:]


def run(context, output, mode, *, model=None, revision=None, axes=None, allow_download=False, precision='auto'):
    import torch
    context=Path(context).resolve(strict=True); out=Path(output).resolve()
    if out.exists() or out==context or out.is_relative_to(context): raise ValueError('new output directory outside HD context required')
    r,image,K=load(context); job=Path(r['job']).resolve()
    if out==job or out.is_relative_to(job): raise ValueError('output must be outside producer job')
    sha=digest(image); context_sha=digest(context/'context.json'); hw=tuple(r['target_hw'])
    if not torch.cuda.is_available(): raise RuntimeError('CUDA required for model inference')
    from gpu_budget import configure,depth_admission
    plan=configure(torch,logging.getLogger(__name__))
    if mode=='dp2':
        model=model or 'l'
        if model not in ('s','b','l','h'): raise ValueError('DP2 model must be s/b/l/h')
        info=depth_admission(model,hw[0]*hw[1]/1e6,plan,precision)
        from depth_pro_2 import create_model_and_transforms
        import depth_pro_2
        net,transform=create_model_and_transforms('depthpro2-'+model,device='cuda',precision={'auto':None,'bf16':torch.bfloat16,'fp16':torch.float16,'fp32':torch.float32}[precision])
        with Image.open(image) as im: rgb=np.array(im.convert('RGB'))
        with torch.inference_mode(): pred=net.infer(transform(rgb),f_px=float(K[0,0]))
        z,f,contract=dp2_prediction(pred,hw,float(K[0,0]))
        arrays=dict(depth=z,focal_px=f,representation='camera_z_m',reference_intrinsics=K)
        report=dict(model='depthpro2-'+model,source_module=str(depth_pro_2.__file__),source_module_sha256=digest(depth_pro_2.__file__),contract=contract,memory_admission=info,actual_inference_hw=list(hw))
    elif mode=='mask':
        from subject_mask import sapiens_alpha,trimap
        a,report=sapiens_alpha(image,'facebook/sapiens2-matting-1b',revision,allow_download=allow_download)
        mask=trimap(a,hw)
        if not (np.any(mask==255) and np.any(mask==0)): raise ValueError('mask lacks confident subject/background')
        arrays=dict(alpha=a,model_id=report['model'],model_revision=report['revision'])
    elif mode=='normals':
        import transformers
        from sapiens_hf_export import REVIEWED_TRANSFORMERS
        if transformers.__version__ not in REVIEWED_TRANSFORMERS: raise RuntimeError('unreviewed Transformers version')
        if model not in ('facebook/sapiens2-normal-0.4b','facebook/sapiens2-normal-0.8b','facebook/sapiens2-normal-1b','facebook/sapiens2-normal-5b') or not re.fullmatch('[a-f0-9]{40}',revision or ''): raise ValueError('explicit supported model and full checkpoint revision required')
        if axes is None: raise ValueError('explicit normal axis convention required')
        from transformers import AutoImageProcessor,AutoModelForNormalEstimation
        opts=dict(revision=revision,local_files_only=not allow_download,trust_remote_code=False)
        if precision not in ('auto','bf16','fp16','fp32'): raise ValueError('invalid normal precision')
        if precision=='bf16' and not torch.cuda.is_bf16_supported(): raise RuntimeError('BF16 CUDA support required')
        if precision=='fp32':
            torch.set_float32_matmul_precision('highest')
            torch.backends.cudnn.allow_tf32=False
        dtype={'bf16':torch.bfloat16,'fp16':torch.float16,'fp32':torch.float32}.get(precision)
        processor=AutoImageProcessor.from_pretrained(model,**opts)
        net=AutoModelForNormalEstimation.from_pretrained(model,**opts,**({'dtype':dtype} if dtype is not None else {})).eval()
        if net.config.model_type!='sapiens2': raise ValueError('unexpected normal architecture')
        dtypes={v.dtype for v in net.parameters() if v.is_floating_point()}
        if len(dtypes)!=1 or (dtype is not None and dtypes!={dtype}): raise RuntimeError('unexpected floating parameter precision')
        actual_dtype=next(iter(dtypes))
        parameter_bytes=sum(v.numel()*v.element_size() for v in net.parameters())
        if parameter_bytes>=plan['allocator_limit_bytes']: raise RuntimeError('normal model parameters exceed GPU allocator budget; no automatic precision fallback')
        net=net.to('cuda')
        with Image.open(image) as im: inputs=processor(im.convert('RGB'),return_tensors='pt')
        inputs={k:(v.to(device='cuda',dtype=actual_dtype) if v.is_floating_point() else v.to('cuda')) for k,v in inputs.items()}
        with torch.inference_mode(): pred=net(**inputs)
        raw_dtype=str(pred.normals.dtype)
        if precision=='fp32' and pred.normals.dtype!=torch.float32: raise RuntimeError('FP32 normal trial returned non-FP32 output')
        if not torch.isfinite(pred.normals).all().item(): raise ValueError('nonfinite raw normals; no automatic fallback')
        pred.normals=pred.normals.float()
        n,raw=normal_arrays(processor,pred,hw,axes)
        arrays=dict(normals=n,normal_convention='camera_xyz_aligned',normal_source=model,normal_revision=revision,normal_axes=np.array(axes),raw_inference_hw=raw,reference_intrinsics=K)
        report=dict(model=model,revision=revision,processor_version=transformers.__version__,raw_output_hw=list(raw),model_input_hw=list(inputs['pixel_values'].shape[-2:]),axes=np.array(axes).tolist(),axis_semantics='explicit user-supplied; not independently validated',precision=precision,parameter_dtype=str(actual_dtype),parameter_bytes=parameter_bytes,raw_output_dtype=raw_dtype,postprocess_dtype='torch.float32',allocator_budget=plan)
    else: raise ValueError('unknown evidence mode')
    if digest(image)!=sha or digest(context/'context.json')!=context_sha: raise ValueError('HD context changed during inference')
    out.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(out/'evidence.npz',**arrays,image_sha256=sha,context_sha256=context_sha)
    if mode=='mask': Image.fromarray(mask).save(out/'mask.png')
    report.update(schema='sharp2.hd_evidence/1',status='diagnostic_only',mode=mode,target_hw=list(hw),rgb_sha256=sha,context_sha256=context_sha,artifact_sha256=digest(out/'evidence.npz'),peak_allocated_bytes=torch.cuda.max_memory_allocated(),metric_validated=False,geometry_published=False)
    atomic_manifest(out/'report.json',report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('context');p.add_argument('mode',choices=('dp2','mask','normals'));p.add_argument('--output',required=True);p.add_argument('--model');p.add_argument('--revision');p.add_argument('--axes',type=json.loads);p.add_argument('--allow-download',action='store_true');p.add_argument('--precision',choices=('auto','bf16','fp16','fp32'),default='auto');a=p.parse_args();print(json.dumps(run(a.context,a.output,a.mode,model=a.model,revision=a.revision,axes=a.axes,allow_download=a.allow_download,precision=a.precision),indent=2,allow_nan=False))

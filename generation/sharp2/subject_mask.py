"""Optional human matting / explicit SAM selection for the exact cached image.

No dependency installation, no background download by default, no automatic
largest-segment heuristic, no changes to the immutable producer. Alpha is
model evidence, not calibrated confidence or certified 3D membership.
"""
import argparse
import json
from pathlib import Path
import re
import numpy as np
from PIL import Image
from metric_integrity import digest
from metric_artifacts import atomic_manifest


def trimap(alpha, hw):
    a=np.asarray(alpha)
    if a.shape!=tuple(hw) or a.dtype.kind!='f' or not np.isfinite(a).all() or np.any((a<0)|(a>1)):
        raise ValueError('invalid aligned alpha')
    return np.where(a>=.99,255,np.where(a<=.01,0,128)).astype(np.uint8)


def read_aligned_mask(path,image,hw):
    path=Path(path);image=Path(image);h,w=hw
    if path.suffix.lower()=='.npz':
        with np.load(path,allow_pickle=False) as data:
            if str(data['image_sha256'].item())!=digest(image):raise ValueError('Mask RGB digest mismatch')
            mask=trimap(data['alpha'],hw)
    else:
        with Image.open(path) as im:
            if im.mode not in ('1','L') or im.size!=(w,h):raise ValueError(f'expected aligned grayscale mask {w}x{h}; no automatic resize')
            mask=np.array(im.convert('L'),copy=True)
    return mask


def matting_alpha(processor,outputs,hw):
    # The reviewed matting postprocessor resizes; it does not invert a crop/pad.
    if getattr(processor,'do_pad',None) is not False or getattr(processor,'do_center_crop',None) is not False or getattr(processor,'do_resize',None) is not True:
        raise ValueError('matting requires full-image resize without crop/pad')
    result=processor.post_process_image_matting(outputs,target_sizes=[tuple(hw)])
    if len(result)!=1:raise ValueError('expected one matting result')
    a=result[0]['alpha']
    if hasattr(a,'detach'):a=a.detach().float().cpu().numpy()
    if np.asarray(a).shape!=(1,*hw):raise ValueError('unexpected alpha shape')
    a=np.asarray(a[0],dtype=np.float32);trimap(a,hw)
    return a


def sapiens_alpha(image,model_id,revision,*,device='cuda',allow_download=False):
    import torch,transformers
    from sapiens_hf_export import REVIEWED_TRANSFORMERS
    if transformers.__version__ not in REVIEWED_TRANSFORMERS:raise RuntimeError('Unreviewed Transformers version; no dependency changes performed')
    if model_id!='facebook/sapiens2-matting-1b' or not re.fullmatch(r'[0-9a-f]{7,40}',revision or ''):
        raise ValueError('explicit pinned SAPIENS2 matting model revision required')
    from transformers import AutoImageProcessor,AutoModelForImageMatting
    opts=dict(revision=revision,local_files_only=not allow_download,trust_remote_code=False)
    processor=AutoImageProcessor.from_pretrained(model_id,**opts)
    model=AutoModelForImageMatting.from_pretrained(model_id,**opts).eval().to(device)
    actual=getattr(model.config,'_commit_hash',None)
    if actual is None and len(revision)==40:actual=revision
    if not isinstance(actual,str) or not re.fullmatch(r'[0-9a-f]{40}',actual) or not actual.startswith(revision):raise ValueError('unresolved matting model commit')
    if getattr(model.config,'model_type',None)!='sapiens2':raise ValueError('unexpected matting architecture')
    with Image.open(image) as im:rgb=im.convert('RGB')
    inputs=processor(rgb,return_tensors='pt').to(device)
    with torch.inference_mode():outputs=model(**inputs)
    a=matting_alpha(processor,outputs,(rgb.height,rgb.width))
    return a,dict(model=model_id,revision=actual,processor_version=transformers.__version__,method='sapiens2_human_matting')


def sam_alpha(proposals,image,hw,indices):
    if not indices or len(set(indices))!=len(indices) or any(type(i) is not int or i<0 for i in indices):raise ValueError('explicit unique SAM segment indices required')
    with np.load(proposals,allow_pickle=False) as data:
        if 'image_sha256' not in data or str(data['image_sha256'].item())!=digest(image):raise ValueError('SAM proposal RGB digest mismatch; regenerate sealed proposals')
        segments=data['segments'];size=tuple(map(int,data['segment_size']))
        if segments.dtype!=np.bool_ or segments.ndim!=3 or size!=(segments.shape[2],segments.shape[1]) or tuple(data['image_hw'])!=tuple(hw):raise ValueError('invalid SAM proposal grid')
        if max(indices)>=len(segments):raise ValueError('SAM segment index out of bounds')
        mask=segments[indices].any(0)
        model=str(data['sam_model'].item());revision=str(data['sam_revision'].item())
    # Explicit selection only. Resize in the same whole-image mapping used by
    # semantic_worker; boundary erosion occurs later in mask_regions().
    h,w=hw; a=np.asarray(Image.fromarray(mask.astype(np.uint8)*255).resize((w,h),Image.Resampling.NEAREST),dtype=np.float32)/255.
    return a,dict(model=model,revision=revision,method='explicit_sam_selection',segments=list(indices))


def run(job,output,*,revision=None,proposals=None,segments=None,device='cuda',allow_download=False):
    from native_reference import verify
    job=Path(job).resolve(strict=True);out=Path(output).resolve()
    if out==job or out.is_relative_to(job):raise ValueError('output must be outside producer job')
    if proposals is not None and (revision is not None or not segments):raise ValueError('select either pinned SAPIENS matting or explicit SAM segments')
    if proposals is None and (not revision or segments):raise ValueError('explicit matting revision required')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta['kind']!='image' or len(meta['frames'])!=1 or float(meta.get('metric_scale',1))!=1:raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name'];nr=verify(job,frame);hw=tuple(nr['image_hw']);image=job/'cache'/f'{frame}.png'
    sha=digest(image)
    if sha!=nr['source_sha256']['image']:raise ValueError('native RGB changed')
    ph=digest(proposals) if proposals is not None else None
    if proposals is not None:a,info=sam_alpha(proposals,image,hw,segments)
    else:a,info=sapiens_alpha(image,'facebook/sapiens2-matting-1b',revision,device=device,allow_download=allow_download)
    mask=trimap(a,hw)
    if not (np.any(mask==255) and np.any(mask==0)):raise ValueError('no confident subject and background in matte')
    if digest(image)!=sha or (proposals is not None and digest(proposals)!=ph):raise ValueError('input changed during mask generation')
    out.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(out/'alpha.npz',alpha=a,image_sha256=sha,model_id=info['model'],model_revision=info['revision'])
    Image.fromarray(mask).save(out/'mask.png')
    report=dict(schema='sharp2.subject_mask/1',status='diagnostic_only',job=str(job),frame=frame,image_sha256=sha,image_hw=list(hw),
        source=info,proposals_sha256=ph,thresholds=dict(subject=.99,background=.01),
        counts=dict(subject=int((mask==255).sum()),background=int((mask==0).sum()),unknown=int((mask==128).sum())),
        artifacts={name:digest(out/name) for name in ('alpha.npz','mask.png')},metric_validated=False,independent_view_validated=False)
    atomic_manifest(out/'report.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--revision');p.add_argument('--sam-proposals',type=Path);p.add_argument('--segments',nargs='+',type=int);p.add_argument('--device',choices=('cpu','cuda'),default='cuda');p.add_argument('--allow-download',action='store_true');a=p.parse_args()
    r=run(a.job,a.output,revision=a.revision,proposals=a.sam_proposals,segments=a.segments,device=a.device,allow_download=a.allow_download)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=='__main__':main()

"""Optional isolated SAPIENS2 Transformers exporter (not a core dependency).
Uses upstream post_process_pointmap_estimation exactly once. No guessed axes,
mask, crop, or focal. Output is accepted by engine --human-pointmap only after
XYZ reprojection validation. Run against the exact cached processed RGB PNG.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from metric_integrity import digest
from source_adapters import as_numpy,positive_scalar


# The upstream image_processing_sapiens2.py blob is identical at these tags.
# This is a source contract, not certification of every dependency or model.
REVIEWED_TRANSFORMERS = frozenset(('5.24.1', '5.25.0', '5.26.0', '5.27.0'))

def export_outputs(processor, outputs, image, mask, output, axes, model_id, revision, *, processor_version=None):
    image,mask,output=map(Path,(image,mask,output))
    if output.resolve() in (image.resolve(),mask.resolve()): raise ValueError('Cannot overwrite input')
    rgb_hash=digest(image); mask_hash=digest(mask)
    with Image.open(image) as im: shape=(im.height,im.width)
    r=np.asarray(axes,dtype=np.float64)
    if r.shape!=(3,3) or not np.allclose(r@r.T,np.eye(3),atol=1e-6): raise ValueError('Explicit orthogonal axes required')
    with np.load(mask,allow_pickle=False) as m:
        if str(m['image_sha256'].item())!=rgb_hash: raise ValueError('Mask RGB digest mismatch')
        a=np.asarray(m['alpha'],dtype=np.float32)
    if a.shape!=shape or not np.isfinite(a).all() or np.any((a<0)|(a>1)) or not (a>.8).any(): raise ValueError('Invalid aligned foreground mask')
    if not model_id.strip() or not revision.strip(): raise ValueError('Model and revision required')
    raw_shape=tuple(outputs.pointmaps.shape)
    if len(raw_shape)!=4 or raw_shape[:2]!=(1,3): raise ValueError('Expected single BCHW pointmap')
    # The upstream function divides by scales when present. Reject relative-only outputs.
    positive_scalar(outputs.scales,'SAPIENS metric scale')
    result=processor.post_process_pointmap_estimation(outputs,source_sizes=[shape],target_sizes=[shape])
    p=as_numpy(result[0]['pointmap'])
    if p.shape!=(3,*shape) or p.dtype.kind!='f': raise ValueError('Unexpected postprocessed pointmap raster')
    p=np.moveaxis(p,0,-1).astype(np.float32,copy=False)
    if digest(image)!=rgb_hash or digest(mask)!=mask_hash: raise ValueError('Input changed during export')
    provenance={} if processor_version is None else {"processor_version":str(processor_version)}
    tmp=output.with_name(output.name+'.tmp.npz')
    np.savez_compressed(tmp,points=p,alpha=a,axes=r,rgb_to_map=np.array([[1,0,0],[0,1,0]]),
        image_sha256=rgb_hash,convention='sapiens2_hf_xyz_explicit',pointmap_stage='metric_postprocessed',
        model_id=model_id,model_revision=revision,raw_inference_hw=raw_shape[-2:],
        upstream_scale_divisor_applied=positive_scalar(outputs.scales,'SAPIENS metric scale'),mask_sha256=mask_hash,**provenance)
    tmp.replace(output)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('image'); p.add_argument('mask'); p.add_argument('output')
    p.add_argument('--axes',required=True,help='JSON 3x3 matrix mapping native XYZ to X right,Y down,Z forward')
    p.add_argument('--model',default='facebook/sapiens2-pointmap-1b'); p.add_argument('--revision',required=True)
    p.add_argument('--device',default='cuda'); a=p.parse_args()
    import torch,transformers
    if transformers.__version__ not in REVIEWED_TRANSFORMERS: raise RuntimeError('Unreviewed Transformers version; use a reviewed pinned environment')
    from transformers import AutoImageProcessor,AutoModelForPointmapEstimation
    image_hash=digest(a.image)
    with Image.open(a.image) as f: im=f.convert('RGB')
    processor=AutoImageProcessor.from_pretrained(a.model,revision=a.revision)
    model=AutoModelForPointmapEstimation.from_pretrained(a.model,revision=a.revision).eval().to(a.device)
    inputs=processor(im,return_tensors='pt').to(a.device)
    with torch.inference_mode(): outputs=model(**inputs)
    if digest(a.image)!=image_hash: raise ValueError('RGB changed during inference')
    export_outputs(processor,outputs,a.image,a.mask,a.output,json.loads(a.axes),a.model,a.revision,processor_version=transformers.__version__)

if __name__=='__main__': main()

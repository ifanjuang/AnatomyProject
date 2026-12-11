"""Optional isolated neural workers. No automatic dependency installation."""
import argparse, json
from pathlib import Path
import numpy as np
from PIL import Image

def main():
    p=argparse.ArgumentParser(); p.add_argument('job'); p.add_argument('mode',choices=['normals','sam']); p.add_argument('--model',required=True); p.add_argument('--resolution',type=int,default=768); p.add_argument('--revision'); a=p.parse_args()
    import torch
    from gpu_budget import configure
    import logging
    configure(torch,logging.getLogger(__name__))
    root=Path(a.job); cache=root/'cache'; folder=root/'semantic'; folder.mkdir(exist_ok=True)
    if a.mode=='normals':
        try:
            from diffusers import MarigoldNormalsPipeline
        except ModuleNotFoundError as e:
            if e.name == 'diffusers':
                raise RuntimeError(
                    'Semantic normals dependency missing: diffusers. '
                    'Run semantic-deps.ps1 -Install from the Sharp2 plugin folder.'
                ) from e
            raise
        pipe=MarigoldNormalsPipeline.from_pretrained(a.model,torch_dtype=torch.float16,revision=a.revision).to('cuda')
    else:
        try:
            from transformers import pipeline
        except ModuleNotFoundError as e:
            if e.name == 'transformers':
                raise RuntimeError(
                    'Semantic SAM dependency missing: transformers. '
                    'Run semantic-deps.ps1 -Install from the Sharp2 plugin folder.'
                ) from e
            raise
        pipe=pipeline('mask-generation',model=a.model,device=0,revision=a.revision)
    for m in json.loads((cache/'depth_manifest.json').read_text())['frames']:
        name=m['name']; image_path=cache/(name+'.png')
        from metric_integrity import digest
        rgb_hash=digest(image_path)
        im=Image.open(image_path).convert('RGB'); w,h=im.size
        with torch.inference_mode():
            if a.mode=='normals':
                result=pipe(im,processing_resolution=a.resolution,match_input_resolution=True,ensemble_size=3,output_uncertainty=True)
                from source_adapters import marigold_normals
                n,u=marigold_normals(result.prediction[0],result.uncertainty[0],(h,w))
                if digest(image_path)!=rgb_hash: raise RuntimeError("Normal source image changed during inference")
                data=dict(normals=n,uncertainty=u,normal_convention="camera_xyz_aligned",
                          image_sha256=rgb_hash,normal_source=a.model,normal_revision=a.revision or "unresolved",
                          normal_processing_resolution=a.resolution)
            else:
                im2=im.copy(); im2.thumbnail((a.resolution,a.resolution)); result=pipe(im2,points_per_batch=16)
                sw,sh=im2.size; boundary=np.zeros((h,w),bool); segments=[]; scores=[]
                raw_scores=result.get('scores')
                if raw_scores is None: raw_scores=[1.0]*len(result['masks'])
                for mask,score in zip(result['masks'],raw_scores):
                    small=np.asarray(mask,dtype=np.uint8)>0
                    if small.shape!=(sh,sw): small=np.asarray(Image.fromarray(small.astype(np.uint8)*255).resize((sw,sh),Image.Resampling.NEAREST))>0
                    if small.sum()<64: continue
                    segments.append(small); scores.append(float(score) if np.isfinite(score) else 0.0)
                    b=np.asarray(Image.fromarray(small.astype(np.uint8)*255).resize((w,h),Image.Resampling.NEAREST))>0
                    boundary[1:] |= b[1:]!=b[:-1]; boundary[:-1] |= b[1:]!=b[:-1]; boundary[:,1:] |= b[:,1:]!=b[:,:-1]; boundary[:,:-1] |= b[:,1:]!=b[:,:-1]
                stack=np.stack(segments).astype(bool) if segments else np.zeros((0,sh,sw),bool)
                if digest(image_path)!=rgb_hash:raise RuntimeError('SAM source image changed during inference')
                data=dict(boundaries=boundary,segments=stack,segment_scores=np.asarray(scores,np.float32),segment_size=np.asarray([sw,sh],np.int32),
                    image_sha256=rgb_hash,image_hw=np.asarray([h,w],np.int32),sam_model=a.model,sam_revision=a.revision or 'unresolved')
        tmp=folder/(name+'.'+a.mode+'.tmp.npz'); np.savez_compressed(tmp,**data); tmp.replace(folder/(name+'.'+a.mode+'.npz'))
if __name__=='__main__': main()

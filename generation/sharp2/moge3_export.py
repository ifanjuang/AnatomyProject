"""Run pinned MoGe-3 in its own already installed environment on sealed R0 RGB.
No automatic installs or downloads. Explicit local checkpoint and source identity.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image
from metric_integrity import digest
from source_adapters import moge3_prediction

SOURCE_REVISION='74fbce054ebed49800de42d0ad0e83495065719a'


def export(pred, image, output, focal, model, revision, *, source_revision=SOURCE_REVISION):
    image,output=Path(image),Path(output)
    if output.exists():raise FileExistsError(output)
    sha=digest(image)
    with Image.open(image) as im: hw=(im.height,im.width)
    z,k,valid,report=moge3_prediction(pred,hw,model_id=model,model_revision=revision,metric_checkpoint=True)
    from camera_contract import intrinsics
    if not np.allclose(k,intrinsics(focal,hw),rtol=0,atol=.001):raise ValueError('MoGe fixed-FOV camera does not match R0; no silent ray reinterpretation')
    def cpu(v):return v.detach().cpu().numpy() if hasattr(v,'detach') else np.asarray(v)
    payload={key:cpu(pred[key]) for key in ('points','depth','mask','intrinsics')}
    if 'normal' in pred:
        n=cpu(pred['normal'])
        if n.shape!=(*hw,3) or n.dtype.kind!='f':raise ValueError('invalid normal output')
        payload.update(normal=n,normal_convention='moge3_opencv_xyz')
    if digest(image)!=sha:raise ValueError('RGB changed during export')
    output.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive publication, never overwrite a raw evidence artifact.
    with output.open('xb') as handle:
        np.savez_compressed(handle,**payload,image_sha256=sha,model_id=model,model_revision=revision,
            metric_checkpoint=True,source_revision=source_revision)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--checkpoint',required=True,type=Path);p.add_argument('--checkpoint-sha256',required=True)
    p.add_argument('--model-id',choices=('Ruicheng/moge-3-vitl','Ruicheng/moge-3-vitg'),required=True)
    p.add_argument('--source-root',required=True,type=Path);p.add_argument('--resolution-level',type=int,choices=range(10),default=9)
    p.add_argument('--refine-steps',type=int,choices=range(9),default=3);a=p.parse_args()
    if digest(a.checkpoint)!=a.checkpoint_sha256:raise ValueError('checkpoint digest mismatch')
    revision=subprocess.check_output(['git','-C',str(a.source_root),'rev-parse','HEAD'],text=True).strip()
    if revision!=SOURCE_REVISION:raise ValueError('unreviewed MoGe source revision')
    if subprocess.check_output(['git','-C',str(a.source_root),'status','--porcelain','--untracked-files=no'],text=True).strip():raise ValueError('MoGe source has tracked changes')
    import torch
    from moge.model.v3 import MoGeModel
    import inspect
    if not Path(inspect.getfile(MoGeModel)).resolve().is_relative_to(a.source_root.resolve()):raise ValueError('MoGe import is not from reviewed source checkout')
    meta=json.loads((a.job/'animation.json').read_text(encoding='utf-8'));frames=meta['frames']
    if len(frames)!=1:raise ValueError('expected one sealed still')
    m=frames[0];image=a.job/'cache'/(m['name']+'.png');sha=digest(image)
    f=float(m['focal_px']);w=int(m['width']);h=int(m['height'])
    with Image.open(image) as im:rgb=np.asarray(im.convert('RGB')).copy()
    if rgb.shape!=(h,w,3) or not math.isfinite(f) or f<=0:raise ValueError('invalid cached camera')
    if not torch.cuda.is_available():raise RuntimeError('MoGe-3 CUDA environment unavailable')
    model=MoGeModel.from_pretrained(str(a.checkpoint.resolve())).eval().to('cuda')
    x=torch.as_tensor(rgb,device='cuda').permute(2,0,1).float()/255
    with torch.inference_mode():pred=model.infer(x,fov_x=math.degrees(2*math.atan(w/(2*f))),force_projection=True,apply_mask=True,resolution_level=a.resolution_level,refine_steps=a.refine_steps)
    if digest(image)!=sha or digest(a.checkpoint)!=a.checkpoint_sha256:raise ValueError('input changed during MoGe inference')
    r=export(pred,image,a.output,f,a.model_id,a.checkpoint_sha256,source_revision=revision)
    print(json.dumps(r,allow_nan=False))

if __name__=='__main__':main()

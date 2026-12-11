"""Run pinned SAM 3D Body in its own CUDA worker; export raw model evidence only.
Requires trusted local Meta checkpoints and explicit aligned person mask. No downloads.
"""
import argparse
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from metric_integrity import digest
from camera_contract import intrinsics
from mhr_evidence import prediction

REVISION='b5c765a0d89d789985e186d396315e7590887b94'


def run(image,mask,output,source,checkpoint,mhr,focal,*,full=False):
    image,mask,output,source,checkpoint,mhr=map(lambda p:Path(p).resolve(),(image,mask,output,source,checkpoint,mhr))
    if output.suffix.lower()!='.npz' or output.exists():raise ValueError('new NPZ output required')
    if not output.parent.is_dir():raise ValueError('output parent must exist')
    def git(*args):return subprocess.check_output(['git','-C',str(source),*args],text=True).strip()
    if git('rev-parse','HEAD')!=REVISION or git('status','--porcelain'):raise ValueError('expected reviewed clean SAM 3D Body source '+REVISION)
    config=checkpoint.parent/'model_config.yaml'
    inputs={k:digest(p) for k,p in [('image',image),('mask',mask),('checkpoint',checkpoint),('mhr',mhr),('config',config)]}
    with Image.open(image) as im:rgb=np.asarray(im.convert('RGB')).copy()
    with Image.open(mask) as im:
        if im.mode not in ('1','L') or im.size!=(rgb.shape[1],rgb.shape[0]):raise ValueError('explicit aligned grayscale mask required')
        a=np.asarray(im.convert('L'))
    # A thresholded visible foreground, not an amodal silhouette.
    y,x=np.nonzero(a>=128)
    if len(y)<128:raise ValueError('insufficient person mask')
    box=np.array([[x.min(),y.min(),x.max()+1,y.max()+1]],dtype=np.float32)
    h,w=rgb.shape[:2];K=intrinsics(focal,(h,w));K[:2,2]+=.5
    import torch
    if not torch.cuda.is_available():raise RuntimeError('SAM 3D Body reviewed estimator requires CUDA')
    sys.path.insert(0,str(source))
    from sam_3d_body import load_sam_3d_body,SAM3DBodyEstimator
    model,cfg=load_sam_3d_body(checkpoint_path=str(checkpoint),mhr_path=str(mhr),device='cuda')
    estimator=SAM3DBodyEstimator(model,cfg)
    outputs=estimator.process_one_image(rgb,bboxes=box,masks=(a>=128).astype(np.uint8)*255,cam_int=torch.tensor(K[None],dtype=torch.float32),inference_type='full' if full else 'body')
    if len(outputs)!=1:raise ValueError('expected exactly one selected subject')
    arrays=prediction(outputs[0],estimator.faces,K)
    if inputs!={k:digest(p) for k,p in [('image',image),('mask',mask),('checkpoint',checkpoint),('mhr',mhr),('config',config)]}:raise ValueError('source changed during inference')
    with output.open('xb') as f:
        try:np.savez_compressed(f,**arrays,schema='sharp2.mhr_evidence/1',source_revision=REVISION,image_sha256=inputs['image'],mask_sha256=inputs['mask'],checkpoint_sha256=inputs['checkpoint'],mhr_sha256=inputs['mhr'],config_sha256=inputs['config'],image_hw=np.array([h,w]),model_scale_status='model_estimated',geometry_published=False,inference_type='full' if full else 'body')
        except BaseException:f.close();output.unlink(missing_ok=True);raise
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('image','mask','output','source','checkpoint','mhr'):p.add_argument('--'+name,required=True)
    p.add_argument('--focal-px',required=True,type=float);p.add_argument('--full',action='store_true');a=p.parse_args();print(run(a.image,a.mask,a.output,a.source,a.checkpoint,a.mhr,a.focal_px,full=a.full))

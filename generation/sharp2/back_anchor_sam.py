"""Select a SAM subject mask for a generated Back Anchor using the prepared rear silhouette.

This worker keeps transformers/torch optional and isolated from the Sharp2 core. It selects
the automatic mask most compatible with the expected subject envelope instead of blindly
using the largest SAM segment (which is often the background).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def _bbox(m):
    yy, xx = np.nonzero(m)
    if not len(xx): return None
    return int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1


def _iou(a, b):
    u = np.count_nonzero(a | b)
    return float(np.count_nonzero(a & b) / u) if u else 0.0


def _bbox_iou(a, b):
    A = _bbox(a); B = _bbox(b)
    if A is None or B is None: return 0.0
    ax0, ay0, ax1, ay1 = A; bx0, by0, bx1, by1 = B
    ix0, iy0, ix1, iy1 = max(ax0,bx0), max(ay0,by0), min(ax1,bx1), min(ay1,by1)
    inter = max(0, ix1-ix0) * max(0, iy1-iy0)
    aa=(ax1-ax0)*(ay1-ay0); bb=(bx1-bx0)*(by1-by0)
    return inter / max(aa+bb-inter,1)


def _center_score(a, b):
    A=_bbox(a);B=_bbox(b)
    if A is None or B is None:return 0.0
    ac=((A[0]+A[2])/2,(A[1]+A[3])/2);bc=((B[0]+B[2])/2,(B[1]+B[3])/2)
    diag=max(((A[2]-A[0])**2+(A[3]-A[1])**2)**.5,1.0)
    d=((ac[0]-bc[0])**2+(ac[1]-bc[1])**2)**.5/diag
    return float(max(0.0,1.0-d/0.25))


def run(image_path, control_manifest, output_mask, *, model='facebook/sam-vit-base', revision=None, resolution=768, device=0):
    data=json.loads(Path(control_manifest).read_text(encoding='utf-8'));target_path=Path(data['controls']['silhouette_image'])
    with Image.open(image_path) as im:
        image=ImageOps.exif_transpose(im).convert('RGB');native=image.size
    with Image.open(target_path) as im:
        target=np.asarray(im.convert('L').resize(native,Image.Resampling.NEAREST))>=128
    from transformers import pipeline
    pipe=pipeline('mask-generation',model=model,device=device,revision=revision)
    work=image.copy();work.thumbnail((int(resolution),int(resolution)))
    result=pipe(work,points_per_batch=16)
    candidates=[]
    masks=result.get('masks') or []
    scores=result.get('scores')
    if scores is None:scores=[1.0]*len(masks)
    for i,(raw,model_score) in enumerate(zip(masks,scores)):
        m=np.asarray(raw,dtype=np.uint8)>0
        if m.shape!=(work.size[1],work.size[0]):
            m=np.asarray(Image.fromarray(m.astype(np.uint8)*255).resize(work.size,Image.Resampling.NEAREST))>=128
        m=np.asarray(Image.fromarray(m.astype(np.uint8)*255).resize(native,Image.Resampling.NEAREST))>=128
        area=int(m.sum())
        if area<64:continue
        iou=_iou(m,target);bi=_bbox_iou(m,target);cs=_center_score(m,target)
        size_ratio=area/max(int(target.sum()),1);size_score=float(np.exp(-abs(np.log(max(size_ratio,1e-6)))))
        score=.55*iou+.20*bi+.12*cs+.08*size_score+.05*float(np.clip(model_score,0,1))
        candidates.append((score,i,m,dict(index=i,score=float(score),iou=iou,bbox_iou=bi,center_score=cs,size_ratio=float(size_ratio),sam_score=float(model_score))))
    if not candidates:raise RuntimeError('SAM produced no viable masks')
    candidates.sort(key=lambda x:(x[0],-x[1]),reverse=True);best=candidates[0]
    out=Path(output_mask);out.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(best[2].astype(np.uint8)*255).save(out)
    report={'selected':best[3],'candidate_count':len(candidates),'model':model,'revision':revision,'resolution':int(resolution),'image':str(Path(image_path).resolve()),'control_manifest':str(Path(control_manifest).resolve())}
    out.with_suffix('.sam.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('image');p.add_argument('control_manifest');p.add_argument('output_mask');p.add_argument('--model',default='facebook/sam-vit-base');p.add_argument('--revision');p.add_argument('--resolution',type=int,default=768);p.add_argument('--device',type=int,default=0);a=p.parse_args(argv)
    r=run(a.image,a.control_manifest,a.output_mask,model=a.model,revision=a.revision,resolution=a.resolution,device=a.device);print(json.dumps(r,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())

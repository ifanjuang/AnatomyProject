"""Expand a RoMa-propagated subject seed using SAM automatic segments.

The propagated seed remains authoritative. SAM segments may add newly revealed portions only
when they overlap that seed sufficiently; giant/background-like segments are rejected.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image
from subject_propagation import erode4


def expand(seed_mask,sam_npz,target_size=None,min_intersection=8,min_seed_coverage=.04,min_segment_precision=.12,max_segment_fraction=.80,erode_pixels=2):
    with Image.open(seed_mask) as im:seed=np.asarray(im.convert('L'))>=128
    with np.load(sam_npz) as f:
        if 'segments' not in f:raise ValueError('SAM artifact does not contain segment masks; regenerate with Dev10 final worker')
        seg=np.asarray(f['segments'],bool);scores=np.asarray(f['segment_scores'],float) if 'segment_scores' in f else np.ones(len(seg))
    if seg.ndim!=3:raise ValueError('invalid SAM segment stack')
    sh,sw=seg.shape[1:] if len(seg) else (max(1,seed.shape[0]),max(1,seed.shape[1]))
    small=np.asarray(Image.fromarray(seed.astype(np.uint8)*255).resize((sw,sh),Image.Resampling.NEAREST))>=128
    union=small.copy();selected=[];seed_area=max(1,int(small.sum()));total=sw*sh
    for i,m in enumerate(seg):
        area=int(m.sum());inter=int((m&small).sum());seed_cov=inter/seed_area;precision=inter/max(1,area);frac=area/total
        if inter>=min_intersection and seed_cov>=min_seed_coverage and precision>=min_segment_precision and frac<=max_segment_fraction:
            union|=m;selected.append({'index':i,'score':float(scores[i]) if i<len(scores) else None,'area':area,'intersection':inter,'seed_coverage':seed_cov,'segment_precision':precision})
    tw,th=(seed.shape[1],seed.shape[0]) if target_size is None else tuple(map(int,target_size))
    out=np.asarray(Image.fromarray(union.astype(np.uint8)*255).resize((tw,th),Image.Resampling.NEAREST))>=128
    out |= np.asarray(Image.fromarray(seed.astype(np.uint8)*255).resize((tw,th),Image.Resampling.NEAREST))>=128
    out=erode4(out,erode_pixels)
    return out,{'segments_total':len(seg),'segments_selected':selected,'seed_pixels':int(seed.sum()),'output_pixels':int(out.sum()),'target_size':[tw,th]}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('seed_mask');p.add_argument('sam_npz');p.add_argument('output');p.add_argument('--width',type=int);p.add_argument('--height',type=int);p.add_argument('--erode',type=int,default=2);a=p.parse_args(argv)
    size=None if a.width is None and a.height is None else (a.width,a.height)
    if (a.width is None)!=(a.height is None):p.error('width and height together')
    m,r=expand(a.seed_mask,a.sam_npz,size,erode_pixels=a.erode);out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(m.astype(np.uint8)*255).save(out);out.with_suffix('.json').write_text(json.dumps(r,indent=2),encoding='utf-8');return r
if __name__=='__main__':main()

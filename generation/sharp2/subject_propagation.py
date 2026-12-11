"""Conservatively propagate an authoritative real-image subject mask to a synthetic view.

Uses RoMa-Omega candidate->anchor dense warp. Pixels with insufficient dense overlap are
excluded. The output is eroded so uncertain boundaries cannot participate in densification.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image


def erode4(mask,iters=1):
    m=np.asarray(mask,bool)
    for _ in range(max(0,int(iters))):
        n=np.zeros_like(m);n[1:-1,1:-1]=m[1:-1,1:-1]&m[:-2,1:-1]&m[2:,1:-1]&m[1:-1,:-2]&m[1:-1,2:];m=n
    return m


def propagate(anchor_mask, roma_dense, target_size=None, min_overlap=.55, erode_pixels=2):
    with Image.open(anchor_mask) as im:am=np.asarray(im.convert('L'))>=128
    with np.load(roma_dense) as f:
        warp=np.asarray(f['warp_ba'],np.float32);overlap=np.asarray(f['overlap_ba'],np.float32);candidate_size=tuple(int(x) for x in f['candidate_size'])
    if warp.ndim!=3 or warp.shape[-1]!=2 or overlap.shape!=warp.shape[:2]:raise ValueError('invalid RoMa dense warp')
    h,w=warp.shape[:2];ah,aw=am.shape
    x=(warp[...,0]+1)*.5*(aw-1);y=(warp[...,1]+1)*.5*(ah-1)
    inside=np.isfinite(x)&np.isfinite(y)&np.isfinite(overlap)&(overlap>=min_overlap)&(x>=0)&(x<=aw-1)&(y>=0)&(y<=ah-1)
    xi=np.clip(np.rint(x).astype(int),0,aw-1);yi=np.clip(np.rint(y).astype(int),0,ah-1)
    small=inside & am[yi,xi]
    if target_size is None:tw,th=candidate_size
    else:tw,th=map(int,target_size)
    if tw<1 or th<1:raise ValueError('invalid target size')
    out=np.asarray(Image.fromarray(small.astype(np.uint8)*255).resize((tw,th),Image.Resampling.NEAREST))>=128
    out=erode4(out,erode_pixels)
    return out,dict(source_pixels=int(am.sum()),small_pixels=int(small.sum()),output_pixels=int(out.sum()),target_size=[tw,th],min_overlap=float(min_overlap),erode_pixels=int(erode_pixels))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('anchor_mask');p.add_argument('roma_dense');p.add_argument('output');p.add_argument('--width',type=int);p.add_argument('--height',type=int);p.add_argument('--min-overlap',type=float,default=.55);p.add_argument('--erode',type=int,default=2);a=p.parse_args(argv)
    size=None if a.width is None and a.height is None else (a.width,a.height)
    if (a.width is None)!=(a.height is None):p.error('width and height must be supplied together')
    mask,report=propagate(a.anchor_mask,a.roma_dense,size,a.min_overlap,a.erode);out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(mask.astype(np.uint8)*255).save(out);(out.with_suffix('.json')).write_text(json.dumps(report,indent=2),encoding='utf-8');return report
if __name__=='__main__':main()

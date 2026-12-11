"""Deterministic, budgeted quadtree sampling of visible image surfaces.

A complete coarse partition is refined where RGB or depth changes. All leaves
cover disjoint pixel regions. No Gaussian is created on an invalid pixel.
Scores are block maxima of adjacent-pixel contrast (not neural confidence).
"""
import math
import numpy as np


def _edge_scores(depth, rgb, valid, stride):
    h,w=depth.shape
    # Process strips; avoid materializing full-resolution XYZ or float RGB.
    scores=np.zeros((math.ceil(h/stride), math.ceil(w/stride)),np.float32)
    cols=np.arange(0,w,stride)
    for y in range(0,h,stride):
        z=depth[y:min(h,y+stride+1)]; v=valid[y:min(h,y+stride+1)]
        c=rgb[y:min(h,y+stride+1)].astype(np.int16)
        e=np.zeros(z.shape,np.float32)
        for axis in (0,1):
            a,b=(z[:-1],z[1:]) if axis==0 else (z[:,:-1],z[:,1:])
            va,vb=(v[:-1],v[1:]) if axis==0 else (v[:,:-1],v[:,1:])
            ca,cb=(c[:-1],c[1:]) if axis==0 else (c[:,:-1],c[:,1:])
            with np.errstate(invalid='ignore',divide='ignore'):
                dd=np.divide(np.abs(a-b),np.maximum(np.minimum(a,b),1e-6),out=np.zeros_like(a),where=va&vb)
            col=np.max(np.abs(ca-cb),axis=-1)/255.
            s=np.maximum(np.minimum(dd*4,1),col)*(va&vb)+(va^vb)
            if axis==0:
                np.maximum(e[:-1],s,out=e[:-1]); np.maximum(e[1:],s,out=e[1:])
            else:
                np.maximum(e[:,:-1],s,out=e[:,:-1]); np.maximum(e[:,1:],s,out=e[:,1:])
        scores[y//stride]=np.maximum.reduceat(e[:stride].max(axis=0),cols)
    return scores


def sample(depth,rgb,valid,budget):
    """Return integer (x,y) and leaf widths/heights, at most budget points."""
    h,w=depth.shape
    if budget<1: raise ValueError('Positive point budget required')
    if h*w<=budget:
        y,x=np.nonzero(valid); return x,y,np.ones(len(x),np.float32),np.ones(len(x),np.float32)
    stride=1
    while math.ceil(h/stride)*math.ceil(w/stride)>max(1,budget//2): stride*=2
    y,x=np.mgrid[:h:stride,:w:stride]; x=x.ravel(); y=y.ravel()
    sizes=np.full(len(x),stride,dtype=np.int32)
    # Split largest contrast blocks first; recompute the score for each level.
    while stride>1:
        slots=(budget-len(x))//3
        if slots<1: break
        level=np.flatnonzero(sizes==stride)
        if not len(level): break
        score=_edge_scores(depth,rgb,valid,stride)[y[level]//stride,x[level]//stride]
        # Stable spatial hash spreads equal-priority splits across the image.
        tie=(x[level].astype(np.uint64)*73856093) ^ (y[level].astype(np.uint64)*19349663)
        order=np.lexsort((tie,-score))
        features=int(np.count_nonzero(score>0.025))
        # Reserve some budget for finer levels when texture/edges warrant it.
        limit=min(slots,len(level))
        if stride>2 and features:
            limit=min(limit,max(1,int(slots*.65)))
        ranked=level[order[:limit]]
        if not len(ranked): break
        half=stride//2
        nx=(x[ranked,None]+np.array([0,half,0,half])).ravel(); ny=(y[ranked,None]+np.array([0,0,half,half])).ravel()
        keep_child=(nx<w)&(ny<h); keep=np.ones(len(x),bool); keep[ranked]=False
        x=np.concatenate((x[keep],nx[keep_child])); y=np.concatenate((y[keep],ny[keep_child])); sizes=np.concatenate((sizes[keep],np.full(keep_child.sum(),half,np.int32)))
        stride=half
    ww=np.minimum(sizes,w-x); hh=np.minimum(sizes,h-y)
    cx=x+(ww-1)//2; cy=y+(hh-1)//2
    # Prefer the centre; if invalid, find a real valid pixel in that leaf.
    missing=np.flatnonzero(~valid[cy,cx]); keep=np.ones(len(cx),bool)
    # Skip empty cells in vectorized blocks; don't loop over millions of sky pixels.
    keep[missing]=False
    possible=[]
    for size in np.unique(sizes[missing]):
        ids=missing[sizes[missing]==size]
        row_any=np.logical_or.reduceat(valid,np.arange(0,w,size),axis=1)
        cell_any=np.logical_or.reduceat(row_any,np.arange(0,h,size),axis=0)
        possible.extend(ids[cell_any[y[ids]//size,x[ids]//size]].tolist())
    for i in possible:
        ys,xs=np.nonzero(valid[y[i]:y[i]+hh[i],x[i]:x[i]+ww[i]])
        if not len(xs): keep[i]=False; continue
        j=np.argmin((xs-(ww[i]-1)/2)**2+(ys-(hh[i]-1)/2)**2)
        cx[i]=x[i]+xs[j]; cy[i]=y[i]+ys[j]; keep[i]=True
    return cx[keep],cy[keep],ww[keep].astype(np.float32),hh[keep].astype(np.float32)

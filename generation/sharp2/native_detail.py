"""RGB-guided depth interpolation for Direct GS stills. No new measured geometry.
Nearest anchor determines validity and surface side; other samples must be on
that same depth surface. All large temporaries are row-blocked.
"""
import math
import numpy as np


def upsample(depth,low_rgb,native_rgb,edge=.05,color_sigma=32.,rows=64):
    d=np.asarray(depth,np.float32); h,w=d.shape; H,W=native_rgb.shape[:2]
    if low_rgb.shape!=(h,w,3) or native_rgb.shape!=(H,W,3) or H<h or W<w or not 0<edge<1 or color_sigma<=0 or rows<1:raise ValueError('Invalid native detail inputs')
    if (H,W)==(h,w):return d.copy()
    if H*W>32_000_000:raise ValueError('Native detail pilot supports up to 32 MP; use Surface HD or a smaller source')
    result=np.empty((H,W),np.float32)
    u=np.clip((np.arange(W,dtype=np.float32)+.5)*w/W-.5,0,w-1)
    x0=np.floor(u).astype(np.intp); x1=np.minimum(x0+1,w-1); dx=u-x0; xn=np.floor(u+.5).astype(np.intp)
    for i in range(0,H,rows):
        j=min(i+rows,H); v=np.clip((np.arange(i,j,dtype=np.float32)+.5)*h/H-.5,0,h-1)
        y0=np.floor(v).astype(np.intp); y1=np.minimum(y0+1,h-1); dy=v-y0; yn=np.floor(v+.5).astype(np.intp)
        anchor=d[yn[:,None],xn]; good=np.isfinite(anchor)&(anchor>0)
        target=native_rgb[i:j].astype(np.float32); numerator=np.zeros(anchor.shape,np.float32); denominator=np.zeros_like(numerator)
        for yy,wy in ((y0,1-dy),(y1,dy)):
            for xx,wx in ((x0,1-dx),(x1,dx)):
                z=d[yy[:,None],xx]; valid=np.isfinite(z)&(z>0)
                with np.errstate(invalid='ignore'):
                    compatible=good&valid&(np.abs(z-anchor)<=edge*np.minimum(z,anchor))
                delta=low_rgb[yy[:,None],xx].astype(np.float32)-target
                color=np.exp(-np.mean(delta*delta,axis=-1)/(2*color_sigma**2))
                weight=(wy[:,None]*wx*color*compatible).astype(np.float32)
                numerator+=weight*np.where(compatible,z,0);denominator+=weight
        block=np.divide(numerator,denominator,out=anchor.copy(),where=denominator>1e-10)
        result[i:j]=np.where(good,block,np.nan)
    return result


def native_camera(focal,shape,native_shape):
    h,w=shape; H,W=native_shape
    if min(h,w,H,W)<=0 or not math.isfinite(focal) or focal<=0:raise ValueError('Invalid focal or dimensions')
    # Single-focal pinhole contract. Reject materially changed aspect ratio.
    if not math.isclose(W/w,H/h,rel_tol=.005):raise ValueError('Native and analysis aspect ratios differ; no safe camera transfer')
    return focal*W/w

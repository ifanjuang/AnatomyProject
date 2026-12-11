"""CPU reference geometry; camera convention +Z, pixel centres at integer coordinates."""
import numpy as np

def unproject(depth, fx, fy=None, cx=None, cy=None):
    d=np.asarray(depth,dtype=np.float32); h,w=d.shape
    fy=fx if fy is None else fy; cx=(w-1)/2 if cx is None else cx; cy=(h-1)/2 if cy is None else cy
    if min(fx,fy)<=0: raise ValueError('Positive focal required')
    y,x=np.indices(d.shape,dtype=np.float32)
    return np.stack(((x-cx)*d/fx,(y-cy)*d/fy,d),axis=-1)

def normals(depth,focal,edge=.05):
    d=np.asarray(depth,dtype=np.float32); p=unproject(d,focal)
    dx=p[1:-1,2:]-p[1:-1,:-2]; dy=p[2:,1:-1]-p[:-2,1:-1]
    n=np.cross(dx,dy); length=np.linalg.norm(n,axis=-1)
    c=d[1:-1,1:-1]; valid=np.isfinite(c)&(c>0)&np.isfinite(length)&(length>1e-12)
    for v in (d[1:-1,2:],d[1:-1,:-2],d[2:,1:-1],d[:-2,1:-1]): valid &= np.isfinite(v)&(v>0)&(np.abs(v-c)<=edge*c)
    out=np.full(p.shape,np.nan,dtype=np.float32); out[1:-1,1:-1]=np.divide(n,length[...,None],out=np.full_like(n,np.nan),where=valid[...,None]); return out

def split_alpha(alpha,n):
    if n<1: raise ValueError('Invalid subdivision')
    a=np.asarray(alpha,dtype=np.float64)
    if np.any((a<0)|(a>1)): raise ValueError('Alpha outside [0,1]')
    return -np.expm1(np.log1p(-np.minimum(a,1-1e-15))/n)

def crop_mask(points,near=0,far=0):
    z=np.asarray(points)[...,2]; return np.isfinite(z)&(z>0)&(z>=near)&((z<=far) if far else True)

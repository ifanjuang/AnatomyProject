"""Deterministic geometry analysis maps from metric camera Z (not neural confidence).
Coordinates: OpenCV camera +X right, +Y down, +Z forward; normals oriented +Z.
Compute by row strips to bound temporary allocations on high-resolution images.
"""
from pathlib import Path
import json
import math
import numpy as np
from PIL import Image


def analyze(depth,focal,near=0.,far=0.,edge=.05,rows=128):
    d=np.asarray(depth,dtype=np.float32)
    if d.ndim!=2 or not d.size or not math.isfinite(focal) or focal<=0 or not 0<edge<1 or rows<1:raise ValueError('Invalid geometry map input')
    h,w=d.shape; valid=np.isfinite(d)&(d>0); kept=valid&(d>=near)
    if far:kept &= d<=far
    normal=np.full((h,w,3),np.nan,np.float32); support=np.zeros((h,w),np.uint8); boundary=np.zeros((h,w),bool)
    for i in range(0,h,rows):
        sl=slice(i,min(i+rows,h)); y,x=np.mgrid[sl,:w]; z=d[sl]; ok=valid[sl]; zsafe=np.where(ok,z,0)
        tangents=[]; counts=[]; bd=np.zeros(z.shape,bool)
        for axis in (0,1):
            values=[]; masks=[]
            for sign in (-1,1):
                xx=x+(sign if axis==0 else 0);yy=y+(sign if axis==1 else 0)
                inside=(xx>=0)&(xx<w)&(yy>=0)&(yy<h); xx=np.clip(xx,0,w-1);yy=np.clip(yy,0,h-1)
                other=d[yy,xx]; neighbor=valid[yy,xx]
                with np.errstate(invalid='ignore'):
                    compatible=inside&ok&neighbor&(np.abs(other-z)<=edge*np.minimum(other,z))
                bd |= inside&ok&~compatible
                values.append(np.where(compatible,other,zsafe));masks.append(compatible)
            count=masks[0].astype(np.uint8)+masks[1].astype(np.uint8); counts.append(count)
            dz=(values[1]-values[0])/np.maximum(count,1)
            # Perspective derivative at global pixel coordinates.
            tangent=np.stack(((x-(w-1)/2)*dz/focal,(y-(h-1)/2)*dz/focal,dz),axis=-1).astype(np.float32)
            tangent[...,axis]+=zsafe/focal;tangents.append(tangent)
        n=np.cross(*tangents); length=np.linalg.norm(n,axis=-1); good=ok&(counts[0]>0)&(counts[1]>0)&np.isfinite(length)&(length>1e-12)
        n=np.divide(n,length[...,None],out=np.full_like(n,np.nan),where=good[...,None]);n[n[...,2]<0]*=-1
        normal[sl]=n;support[sl]=np.where(good,counts[0]+counts[1],0);boundary[sl]=bd
    return {'normals':normal,'neighbor_support':support,'depth_edges':boundary,'valid':valid,'kept':kept}


def export(folder,frame,depth,focal,near=0.,far=0.,maps=None):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    maps=analyze(depth,focal,near,far) if maps is None else maps;path=folder/(frame+'.npz');tmp=folder/(frame+'.partial.npz')
    np.savez_compressed(tmp,**maps,focal_px=np.float32(focal));tmp.replace(path)
    def png(name,a):Image.fromarray(a).save(folder/(frame+'_'+name+'.png'))
    n=maps['normals'];vis=np.rint((np.nan_to_num(n,nan=-1)+1)*127.5).clip(0,255).astype(np.uint8);vis[maps['neighbor_support']==0]=0;png('normals',vis)
    png('edges',maps['depth_edges'].astype(np.uint8)*255);png('support',np.rint(maps['neighbor_support']*63.75).astype(np.uint8));png('valid',maps['valid'].astype(np.uint8)*255);png('kept',maps['kept'].astype(np.uint8)*255)
    info={'convention':'camera +X right +Y down +Z forward; normals face +Z; float XYZ [-1,1], NaN invalid','support':'number of same-depth neighbors out of 4, not learned confidence; zero if normal unavailable','edge_relative_threshold':.05,'focal_px':float(focal),'shape':list(depth.shape),'near_m':near,'far_m':far,'valid_fraction':float(maps['valid'].mean()),'normal_fraction':float((maps['neighbor_support']>0).mean())}
    (folder/(frame+'.json')).write_text(json.dumps(info,indent=2),encoding='utf-8');return info

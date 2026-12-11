"""Opt-in conservative camera-space Gaussian fusion and adaptive surface sampling."""
import numpy as np
from ply_audit import columns
from scene_maps import analyze

XYZ=('x','y','z'); S=('scale_0','scale_1','scale_2'); Q=('rot_0','rot_1','rot_2','rot_3')
def project(p,d,f):
    h,w=d.shape; z=p[:,2]; safe=np.where(z>0,z,1)
    u=np.rint(p[:,0]*f/safe+(w-1)/2); v=np.rint(p[:,1]*f/safe+(h-1)/2)
    inside=np.isfinite(p).all(1)&(z>0)&(u>=0)&(u<w)&(v>=0)&(v<h)
    x=np.clip(np.nan_to_num(u),0,w-1).astype(int); y=np.clip(np.nan_to_num(v),0,h-1).astype(int)
    obs=d[y,x]; good=inside&np.isfinite(obs)&(obs>0)&(abs(z-obs)<=.02*obs)
    return x,y,good

def footprint_allowed(p, radius, f, allowed, near=0., far=0.):
    """Conservative projected bounding rectangle of a 3-sigma sphere."""
    h,w=allowed.shape; z=p[:,2]; low=z-radius
    valid=np.isfinite(p).all(1)&np.isfinite(radius)&(radius>=0)&(low>0)&(low>=near)
    if far: valid &= z+radius<=far
    safe=np.where(valid,low,1.); center=np.where(valid,z,1.)
    u=p[:,0]*f/center+(w-1)/2; v=p[:,1]*f/center+(h-1)/2
    ru=f*radius*(1+np.abs(p[:,0])/center)/safe
    rv=f*radius*(1+np.abs(p[:,1])/center)/safe
    x0=np.floor(u-ru); x1=np.ceil(u+ru); y0=np.floor(v-rv); y1=np.ceil(v+rv)
    valid &= (x0>=0)&(y0>=0)&(x1<w)&(y1<h)
    ids=np.flatnonzero(valid); result=np.zeros(len(p),bool)
    integral=np.pad((~allowed).astype(np.int64),((1,0),(1,0))).cumsum(0).cumsum(1)
    a,b,c,e=(q[ids].astype(np.int64) for q in (x0,x1,y0,y1))
    result[ids]=(integral[e+1,b+1]-integral[c,b+1]-integral[e+1,a]+integral[c,a])==0
    return result

def refine(v,d,rgb,f,budget,boundary=None,normals=None,uncertainty=None,fill=True,subject=None,near=0.,far=0.,maps=None):
    if budget<1 or len(v)>budget: raise ValueError('Base exceeds budget; refusing destructive truncation')
    d=np.asarray(d,np.float32); h,w=d.shape
    if rgb.shape!=(h,w,3): raise ValueError('RGB/depth mismatch')
    maps=analyze(d,f) if maps is None else maps; edge=maps['depth_edges'].copy()
    subject=np.zeros(d.shape,bool) if subject is None else np.asarray(subject,bool)
    if subject.shape!=d.shape: raise ValueError('Subject mask shape mismatch')
    allowed=subject & maps['kept'] & (d>=near)
    if far: allowed &= d<=far
    # Conservative one-pixel interior; no wraparound.
    interior=np.zeros_like(allowed); interior[1:-1,1:-1]=allowed[1:-1,1:-1]&allowed[:-2,1:-1]&allowed[2:,1:-1]&allowed[1:-1,:-2]&allowed[1:-1,2:]
    allowed=interior
    if boundary is not None: edge |= np.asarray(boundary,bool)
    n=maps['normals']; support=maps['neighbor_support']
    if normals is not None and uncertainty is not None:
        nn=np.asarray(normals,np.float32); nn=nn/np.maximum(np.linalg.norm(nn,axis=-1,keepdims=True),1e-8); nn=np.where(nn[...,2:3]<0,-nn,nn)
        agree=(np.sum(nn*n,axis=-1)>.95)&(uncertainty<.15)&~edge
        n=np.where(agree[...,None],nn,n)
    p=columns(v,XYZ); x,y,good=project(p,d,f); good &= allowed[y,x]&~edge[y,x]&(support[y,x]>=3)
    # Only reorient already thin, approximately circular tangent footprints.
    s=np.exp(columns(v,S)); q=columns(v,Q); ids=np.flatnonzero(good&(s[:,2]<.35*np.minimum(s[:,0],s[:,1]))&(np.maximum(s[:,0],s[:,1])<1.2*np.minimum(s[:,0],s[:,1])))
    good &= footprint_allowed(p,3*s.max(1),f,allowed & ~edge,near,far)
    ids=ids[good[ids]]
    out=np.array(v,copy=True); target=n[y[ids],x[ids]]; old=q[ids]; old=old/np.maximum(np.linalg.norm(old,axis=1,keepdims=True),1e-8)
    axis=np.stack((2*(old[:,1]*old[:,3]+old[:,0]*old[:,2]),2*(old[:,2]*old[:,3]-old[:,0]*old[:,1]),1-2*(old[:,1]**2+old[:,2]**2)),1)
    ok=np.sum(axis*target,axis=1)>.94; ids=ids[ok]; target=target[ok]; axis=axis[ok]; old=old[ok]
    # Minimal rotation preserves tangent roll.
    delta=np.concatenate((1+np.sum(axis*target,axis=1,keepdims=True),np.cross(axis,target)),1); delta/=np.linalg.norm(delta,axis=1,keepdims=True)
    rot=np.concatenate((delta[:,:1]*old[:,:1]-np.sum(delta[:,1:]*old[:,1:],axis=1,keepdims=True),delta[:,:1]*old[:,1:]+old[:,:1]*delta[:,1:]+np.cross(delta[:,1:],old[:,1:])),1)
    for i,k in enumerate(Q):out[k][ids]=rot[:,i]
    # Identical records still contribute opacity; retain them until render-aware pruning.
    removed=0
    # Fill unrepresented surface pixels, not occluded space. Require a gap in center coverage.
    p=columns(out,XYZ); x,y,good=project(p,d,f); occupied=np.zeros((h,w),bool); occupied[y[good],x[good]]=True
    for dy,dx in ((0,1),(0,-1),(1,0),(-1,0)):
        shifted=np.roll(occupied,(dy,dx),(0,1));
        if dy==1: shifted[0]=False
        if dy==-1: shifted[-1]=False
        if dx==1: shifted[:,0]=False
        if dx==-1: shifted[:,-1]=False
        occupied |= shifted
    yy,xx=np.where(~occupied&~edge&(support>=3)&allowed & (d-3*d/f*.65>=near) & ((d+3*d/f*.65<=far) if far else True)); limit=min(budget-len(out),len(xx),max(1,len(out)//4)) if fill else 0
    if len(xx):
        z=d[yy,xx]; centers=np.stack(((xx-(w-1)/2)*z/f,(yy-(h-1)/2)*z/f,z),1)
        safe=footprint_allowed(centers,3*z/f*.65,f,allowed & ~edge,near,far)
        yy,xx=yy[safe],xx[safe]; limit=min(limit,len(xx))
    if limit:
        # Prefer image detail; stable tie ordering.
        image=rgb.astype(np.float32)/255; detail=np.zeros((h,w),np.float32); detail[:,1:]+=np.abs(np.diff(image,axis=1)).mean(2); detail[1:]+=np.abs(np.diff(image,axis=0)).mean(2)
        sel=np.argsort(-detail[yy,xx],kind='stable')[:limit]; yy,xx=yy[sel],xx[sel]; z=d[yy,xx]; new=np.zeros(limit,dtype=out.dtype)
        for k,a in zip(XYZ,((xx-(w-1)/2)*z/f,(yy-(h-1)/2)*z/f,z)):new[k]=a
        for i in range(3):new['f_dc_'+str(i)]=(rgb[yy,xx,i]/255-.5)/.28209479177387814
        new['opacity']=0.; scale=z/f*.65
        for i,k in enumerate(S):new[k]=np.log(scale*(.15 if i==2 else 1))
        normal=n[yy,xx]; quat=np.stack((1+normal[:,2],-normal[:,1],normal[:,0],np.zeros(limit)),1); quat/=np.linalg.norm(quat,axis=1,keepdims=True)
        for i,k in enumerate(Q):new[k]=quat[:,i]
        out=np.concatenate((out,new))
    return out,dict(initial=len(v),final=len(out),reoriented=len(ids),duplicates_removed=removed,filled=limit)

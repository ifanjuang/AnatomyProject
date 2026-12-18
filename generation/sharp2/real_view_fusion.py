"""Conservative real-view candidate selection in an explicitly metric frame.
Not a renderer or automatic pose promotion. Depths are camera Z in metres.
"""
import numpy as np
from metric_pose_graph import rigid


def classify_metric(points, depth, intrinsics, pose, *, absolute=.01, relative=.03):
    p=np.asarray(points,float); d=np.asarray(depth,float); K=np.asarray(intrinsics,float); T=rigid(pose)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all(): raise ValueError('invalid points')
    if d.ndim!=2 or not d.size or K.shape!=(3,3) or not np.isfinite(K).all() or min(K[0,0],K[1,1])<=0 or not np.allclose(K[2],[0,0,1]): raise ValueError('invalid calibration')
    if not np.isfinite([absolute,relative]).all() or min(absolute,relative)<0: raise ValueError('invalid tolerance')
    q=(p-T[:3,3])@T[:3,:3]; ids=np.flatnonzero(q[:,2]>1e-8); h=q[ids]@K.T
    uv=h[:,:2]/h[:,2,None]; inside=(uv[:,0]>=0)&(uv[:,0]<=d.shape[1]-1)&(uv[:,1]>=0)&(uv[:,1]<=d.shape[0]-1); ids=ids[inside]; uv=uv[inside]
    x,y=uv.T; x0=np.floor(x).astype(int); y0=np.floor(y).astype(int); x1=np.minimum(x0+1,d.shape[1]-1); y1=np.minimum(y0+1,d.shape[0]-1)
    dx=x-x0; dy=y-y0
    samples=np.stack([d[y0,x0],d[y0,x1],d[y1,x0],d[y1,x1]],axis=1)
    weights=np.stack([(1-dx)*(1-dy),dx*(1-dy),(1-dx)*dy,dx*dy],axis=1)
    active=weights>1e-10; valid=np.isfinite(samples)&(samples>0)
    z=np.sum(np.where(active&valid,samples,0)*weights,axis=1)
    lo=np.min(np.where(active,samples,np.inf),axis=1); hi=np.max(np.where(active,samples,-np.inf),axis=1)
    spread=hi-lo; base=np.maximum(absolute,relative*z)
    good=np.all(~active|valid,axis=1)&(spread<=2*base)&(z>0)
    ids=ids[good]; z=z[good]; delta=q[ids,2]-z; tol=base[good]+.5*spread[good]
    out=np.zeros(len(p),np.uint8); out[ids]=np.where(delta>tol,2,np.where(delta< -tol,3,1)); return out


def select(points, source_index, views, *, anchor=0, min_other_support=1, chunk=65536,
           include_evidence=False):
    """Return masks; preserve anchor externally. Source and other views must agree.
    Anchor-consistent candidates are duplicates by depth, not proven PLY duplicates.
    Unknown/occluded surfaces without independent support remain hypotheses.
    Optional evidence includes the anchor depth class and count of supporting non-source views.
    """
    p=np.asarray(points); n=len(views)
    if not 0<=source_index<n or not 0<=anchor<n or source_index==anchor or not 1<=min_other_support<n or chunk<1: raise ValueError('invalid selection policy')
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all(): raise ValueError('invalid points')
    result={k:np.zeros(len(p),bool) for k in ('keep','hypothesis','duplicate','contradiction','source_invalid')}
    if include_evidence:
        result['anchor_depth_class'] = np.zeros(len(p), dtype=np.uint8)
        result['other_support_count'] = np.zeros(len(p), dtype=np.intp)
    for start in range(0,len(p),chunk):
        sl=slice(start,start+chunk); statuses=np.stack([classify_metric(p[sl],*v) for v in views]); own=statuses[source_index]==1; conflict=np.any(statuses==3,axis=0); dup=statuses[anchor]==1; support=np.sum(statuses==1,axis=0)-own.astype(int)
        eligible=own&~conflict&~dup
        result['keep'][sl]=eligible&(support>=min_other_support)
        result['hypothesis'][sl]=eligible&(support<min_other_support)
        result['contradiction'][sl]=conflict
        result['source_invalid'][sl]=~conflict&~own
        result['duplicate'][sl]=own&~conflict&dup
        if include_evidence:
            result['anchor_depth_class'][sl] = statuses[anchor]
            result['other_support_count'][sl] = support
    return result

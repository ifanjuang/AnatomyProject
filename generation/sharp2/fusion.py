"""Conservative depth fusion primitives, not a Gaussian renderer.
All depths must already share the same metric scale and calibrated poses.
"""
import numpy as np

def classify(points, depth, focal, camera_to_reference, relative_tolerance=.03, absolute_tolerance=.01):
    """Classify reference-space points against a camera Z map.
    0 unknown, 1 consistent, 2 occluded, 3 contradicts observed free space.
    """
    p=np.asarray(points,dtype=float); d=np.asarray(depth); h,w=d.shape
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(focal) or focal<=0: raise ValueError('Invalid points or focal')
    if not np.isfinite([relative_tolerance,absolute_tolerance]).all() or min(relative_tolerance,absolute_tolerance)<0: raise ValueError('Invalid tolerance')
    pose=np.asarray(camera_to_reference,dtype=float)
    q=(p-pose[:3,3])@pose[:3,:3]; z=q[:,2]
    good=np.isfinite(q).all(axis=1)&(z>0); ids=np.flatnonzero(good)
    u=np.rint(q[ids,0]*focal/z[ids]+(w-1)/2); v=np.rint(q[ids,1]*focal/z[ids]+(h-1)/2)
    inside=(u>=0)&(u<w)&(v>=0)&(v<h); ids=ids[inside]; obs=d[v[inside].astype(int),u[inside].astype(int)]
    valid=np.isfinite(obs)&(obs>0); ids=ids[valid]; obs=obs[valid]
    delta=z[ids]-obs; tol=np.maximum(absolute_tolerance,relative_tolerance*obs)
    out=np.zeros(len(p),dtype=np.uint8); out[ids]=np.where(delta>tol,2,np.where(delta< -tol,3,1)); return out

def fill_candidates(points, reference_depth, focal, pose, **kwargs):
    """Keep only unobserved or occluded candidates; reject duplicates/conflicts.
    Caller must independently validate candidate geometry and camera alignment.
    """
    status=classify(points,reference_depth,focal,pose,**kwargs)
    return (status==0)|(status==2)

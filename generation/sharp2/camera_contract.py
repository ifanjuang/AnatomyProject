"""Undistorted pinhole camera, +Z forward, integer pixel centers.
K is expressed in the raster being sampled; no implicit crop or resize.
"""
import numpy as np


def intrinsics(value, shape=None):
    k=np.asarray(value,dtype=float)
    if k.ndim==0:
        if shape is None or len(shape)!=2: raise ValueError('scalar focal requires raster shape')
        h,w=shape
        k=np.array([[float(k),0,(w-1)/2],[0,float(k),(h-1)/2],[0,0,1.]])
    if k.shape!=(3,3) or not np.isfinite(k).all() or not np.array_equal(k[2],[0,0,1]) or k[1,0]!=0 or min(k[0,0],k[1,1])<=0:
        raise ValueError('invalid pinhole intrinsics')
    return k.copy()


def resize_crop(K, scale_x, scale_y, crop_x=0., crop_y=0.):
    """Crop first, then resize using half-pixel center convention."""
    if not np.isfinite([scale_x,scale_y,crop_x,crop_y]).all() or min(scale_x,scale_y)<=0: raise ValueError('invalid raster transform')
    a=np.array([[scale_x,0,scale_x*(.5-crop_x)-.5],[0,scale_y,scale_y*(.5-crop_y)-.5],[0,0,1.]])
    return a@intrinsics(K)


def projection_jacobian(xyz,K):
    p=np.asarray(xyz,dtype=float); k=intrinsics(K)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() or np.any(p[:,2]<=0): raise ValueError('invalid camera points')
    z=p[:,2]; j=np.empty((len(p),2,3)); j[:,:,:2]=k[:2,:2]/z[:,None,None]
    j[:,:,2]=-(p[:,:2]@k[:2,:2].T)/z[:,None]**2
    return j

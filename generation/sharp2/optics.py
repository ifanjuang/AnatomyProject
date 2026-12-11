"""Centered Brown-Conrady rectification; coefficients describe raw lens distortion.
Output is a centered pinhole with the same focal and dimensions. No auto guessing.
"""
import math
import numpy as np

def coefficients(value):
    v=tuple(float(x) for x in value.split(','))
    if len(v)!=5 or not all(math.isfinite(x) for x in v):
        raise ValueError('Expected k1,k2,p1,p2,k3 (finite)')
    return v

def rectify(rgb,focal,mode='corrected',distortion='0,0,0,0,0'):
    if mode=='corrected': return rgb
    if mode!='brown': raise ValueError('Unsupported lens model')
    if not focal or not math.isfinite(focal) or focal<=0: raise ValueError('Manual or EXIF focal required for lens rectification')
    k1,k2,p1,p2,k3=coefficients(distortion)
    if not any((k1,k2,p1,p2,k3)): return rgb
    import cv2
    h,w=rgb.shape[:2]; K=np.array([[focal,0,(w-1)/2],[0,focal,(h-1)/2],[0,0,1]],dtype=np.float64)
    # Reject mappings that leave the source image: black borders are not scene geometry.
    # Require a separately calibrated crop instead of silently changing the focal.
    mx,my=cv2.initUndistortRectifyMap(K,np.array([k1,k2,p1,p2,k3]),None,K,(w,h),cv2.CV_32FC1)
    if not np.isfinite(mx).all() or not np.isfinite(my).all(): raise ValueError('Invalid distortion mapping')
    if mx.min() < -0.01 or my.min() < -0.01 or mx.max()>w-1+0.01 or my.max()>h-1+0.01:
        raise ValueError('Rectification requires crop or new intrinsics; use externally rectified image for this profile')
    return cv2.remap(rgb,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)

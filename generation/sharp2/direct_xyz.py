"""Opt-in visible-surface 3DGS initialization in explicit native XYZ.

Extracted from the 9E V3.2 comparator, not a second renderer. Coordinates must
already be in the declared +Z-forward camera convention; axes, scale, source
image and camera provenance are caller responsibilities. K bounds footprint
size only: it never changes XYZ centers. No inference or geometry promotion.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from camera_contract import intrinsics


def require(ok, msg):
    if not ok: raise ValueError(msg)


def build_xyz(points, alpha, rgb, common, stride=2, *, K=None, max_points=2_000_000):
    """Use actual XYZ, no projection override. Local finite differences; no bridges
    across rejected neighbors. Reject degenerate and long edges. No hole filling."""
    points,alpha,rgb,common=map(np.asarray,(points,alpha,rgb,common))
    require(points.ndim==3 and points.shape[-1]==3 and points.dtype.kind=='f','expected floating XYZ grid')
    hw=points.shape[:2]
    require(min(hw)>0 and alpha.shape==common.shape==hw and rgb.shape==(*hw,3),'surface grid mismatch')
    require(alpha.dtype.kind=='f' and np.isfinite(alpha).all() and ((alpha>=0)&(alpha<=1)).all(),'invalid alpha')
    require(rgb.dtype==np.uint8 and common.dtype==bool,'expected uint8 RGB and boolean support')
    require(type(stride)==int and stride>=1 and type(max_points)==int and max_points>=1,'invalid sample budget')
    require(((hw[0]+stride-1)//stride)*((hw[1]+stride-1)//stride)<=max_points,'sample budget exceeded; increase stride')
    if K is not None: K=intrinsics(K)
    p=np.asarray(points,np.float32)[::stride,::stride]
    a=np.asarray(alpha,np.float32)[::stride,::stride]
    c=rgb[::stride,::stride]; good=common[::stride,::stride].copy() & (a>.8)
    require(p.shape[:2]==a.shape==good.shape and p.shape[-1]==3,'surface grid mismatch')
    good &= np.isfinite(p).all(-1)&(p[...,2]>0)
    y,x=np.nonzero(good); z=p[y,x]; valid=np.ones(len(x),bool); dirs=[]
    require(len(z)>0,'no valid surface points')
    # Independent screen-space sampling scale, not a global scene median.
    if K is not None:
        K=np.asarray(K,float); require(K.shape==(3,3) and np.isfinite(K).all() and min(K[0,0],K[1,1])>0,'invalid footprint camera')
        pixel=z[:,2]*stride/min(K[0,0],K[1,1])
    else: pixel=None
    for dx,dy in [(1,0),(0,1)]:
        vec=np.zeros_like(z); count=np.zeros(len(x),np.int32)
        for sign in (-1,1):
            yy=np.clip(y+sign*dy,0,p.shape[0]-1);xx=np.clip(x+sign*dx,0,p.shape[1]-1)
            delta=(p[yy,xx]-z)*sign; length=np.linalg.norm(delta,axis=1)
            ok=good[yy,xx]&((yy!=y)|(xx!=x))&np.isfinite(delta).all(1)&(length>1e-10)&(length<.035*z[:,2])
            if pixel is not None: ok &= length < 8*pixel
            vec+=np.where(ok[:,None],delta,0);count+=ok
        dirs.append(vec/np.maximum(count,1)[:,None]);valid &= count>0
    D=np.stack(dirs,axis=-1); ids=np.flatnonzero(valid)
    require(len(ids)>0,'no valid tangent neighbors')
    U,S,_=np.linalg.svd(D[ids],full_matrices=False)
    ok=(S[:,1]>1e-9)&(S[:,0]/np.maximum(S[:,1],1e-12)<30)
    # Reject long tangent edges compared with the typical local sampling scale.
    typical=float(np.median(S[ok,0])) if ok.any() else 0.
    if pixel is None: ok &= S[:,0]<8*typical
    ids=ids[ok];U=U[ok];S=S[ok];require(len(ids)>0,'no nondegenerate tangents')
    n=np.cross(U[:,:,0],U[:,:,1]);R=np.concatenate((U,n[:,:,None]),axis=2)
    q=Rotation.from_matrix(R).as_quat()[:,[3,0,1,2]]
    if pixel is None: sc=np.column_stack((.65*S,.078*S[:,1]))
    else:
        # Keep centers and tangent orientation. Limit visual stretching, not geometry.
        major=np.minimum(.65*S[:,0],2.0*pixel[ids]); minor=np.minimum(.65*S[:,1],major)
        major=np.minimum(major,4*minor)
        sc=np.column_stack((major,minor,.12*minor))
    yy,xx=y[ids],x[ids]
    result={k:np.asarray(v,dtype=np.uint8 if k=='rgb' else np.int32 if k=='uv' else np.float32) for k,v in dict(means=z[ids],quats=q,scales=sc,opacities=.98*a[yy,xx],rgb=c[yy,xx],normal=n,uv=np.stack((xx*stride,yy*stride),1)).items()}
    require(np.isfinite(result['scales']).all() and (result['scales']>0).all(),'invalid Gaussian scales')
    return result


def build_depth(depth, alpha, rgb, common, K, stride=2, *, max_points=2_000_000):
    """Independent camera-Z initialization with explicit integer-pixel intrinsics.

    This is not a reprojection of another provider's XYZ. No scale alignment.
    Invalid depths are excluded; support and matting remain separate inputs.
    """
    z=np.asarray(depth)
    require(z.ndim==2 and z.dtype.kind=='f' and min(z.shape)>0,'expected floating camera Z grid')
    k=intrinsics(K)
    require(type(stride)==int and stride>=1 and type(max_points)==int and max_points>=1,'invalid sample budget')
    require(((z.shape[0]+stride-1)//stride)*((z.shape[1]+stride-1)//stride)<=max_points,'sample budget exceeded; increase stride')
    y,x=np.indices(z.shape,dtype=np.float32)
    rays=np.stack((x,y,np.ones_like(x)),axis=-1)@np.linalg.inv(k).astype(np.float32).T
    with np.errstate(invalid='ignore',over='ignore'):
        points=rays*z.astype(np.float32)[...,None]
    return build_xyz(points,alpha,rgb,common,stride,K=k,max_points=max_points)

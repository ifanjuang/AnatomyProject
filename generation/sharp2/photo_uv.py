"""Subject-only projective photo texture contract (GTAvatar-inspired, independent code).

Source camera: +X right, +Y down, +Z forward; integer pixel centers. Texture UV
has top-left origin and normalized pixel centers. Local coordinates are in
Gaussian tangent standard deviations. The affine map is only a candidate;
exact projective sampling is the reference. No inferred texture on hidden sides.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from camera_contract import intrinsics, projection_jacobian, resize_crop


def project(points, K):
    p = np.asarray(points, dtype=np.float64)
    q = p @ intrinsics(K).T
    with np.errstate(divide='ignore', invalid='ignore'):
        return q[..., :2] / q[..., 2:3]


def photo_camera(K, grid_hw, photo_hw):
    """Use the actual geometry camera and inverse pixel-center grid transform."""
    h, w = grid_hw; H, W = photo_hw
    if min(h,w,H,W) < 1 or H < h or W < w:
        raise ValueError('invalid native photo grid')
    A = resize_crop(np.eye(3), w/W, h/H)
    return np.linalg.solve(A, intrinsics(K)), A


def _taps(uv, hw):
    uv = np.asarray(uv, dtype=np.float64)
    h,w = hw
    if uv.shape[-1] != 2 or min(h,w)<1: raise ValueError('invalid sampling grid')
    # Floating round-off at an exact pixel must not introduce an adjacent tap.
    rounded = np.rint(uv)
    uv = np.where(np.abs(uv-rounded)<1e-8,rounded,uv)
    valid = np.isfinite(uv).all(-1)&(uv[...,0]>=0)&(uv[...,0]<=w-1)&(uv[...,1]>=0)&(uv[...,1]<=h-1)
    u = np.where(valid[...,None],uv,0)
    ij = np.floor(u).astype(np.int64)
    x,y = ij[...,0],ij[...,1]
    fx,fy = u[...,0]-x,u[...,1]-y
    xx=np.stack((x,np.minimum(x+1,w-1),x,np.minimum(x+1,w-1)),-1)
    yy=np.stack((y,y,np.minimum(y+1,h-1),np.minimum(y+1,h-1)),-1)
    weights=np.stack(((1-fx)*(1-fy),fx*(1-fy),(1-fx)*fy,fx*fy),-1)
    return xx,yy,weights,valid


def strict_sample(values, support, uv, *, inverse_depth=False, jump=.035):
    """Bilinear interpolation without mixing invalid taps or depth steps.
    Invalid samples return zero and False, not a background sample.
    """
    a=np.asarray(values); mask=np.asarray(support)
    if a.ndim not in (2,3) or mask.dtype!=bool or mask.shape!=a.shape[:2]:raise ValueError('invalid texture support')
    if inverse_depth and (a.ndim!=2 or not 0<jump<=.1):raise ValueError('invalid inverse depth settings')
    x,y,w,ok=_taps(uv,mask.shape); active=w>0; v=a[y,x]
    finite=np.isfinite(v) if a.ndim==2 else np.isfinite(v).all(-1)
    ok &= np.all(~active|(mask[y,x]&finite),axis=-1)
    if inverse_depth:
        positive=(v>0)&finite; ok &= np.all(~active|positive,axis=-1)
        lo=np.min(np.where(active&positive,v,np.inf),axis=-1)
        hi=np.max(np.where(active&positive,v,-np.inf),axis=-1)
        ok &= hi<=lo*(1+jump)
        reciprocal=np.divide(1.,v,out=np.zeros_like(v,dtype=np.float64),where=positive)
        denom=np.sum(w*reciprocal,-1)
        out=np.divide(1.,denom,out=np.zeros_like(denom),where=ok&(denom>0))
    elif a.ndim==2:
        out=np.sum(w*np.where(active&finite,v,0),-1)
    else:
        out=np.sum(w[...,None]*np.where((active&finite)[...,None],v,0),-2)
    return np.where(ok[...,None],out,0) if a.ndim==3 else np.where(ok,out,0),ok


def native_support(z, core, A, photo_hw, *, jump=.035):
    """Conservative native texture support, in bounded row blocks."""
    z=np.asarray(z); core=np.asarray(core)
    if z.ndim!=2 or core.shape!=z.shape or core.dtype!=bool:raise ValueError('invalid support')
    h,w=photo_hw; out=np.zeros((h,w),bool)
    for y in range(0,h,64):
        yy,xx=np.indices((min(64,h-y),w),dtype=float);yy+=y
        uv=np.stack((xx,yy),-1)@A[:2,:2].T+A[:2,2]
        _,out[y:y+len(yy)]=strict_sample(z,core,uv,inverse_depth=True,jump=jump)
    return out


def mappings(data,K,grid_hw,photo_hw):
    """Build UV centers, Jacobians and right-handed tangent frames per PLY row."""
    Kp,A=photo_camera(K,grid_hw,photo_hw)
    h,w=photo_hw; wh=np.array([w,h],float)
    p=np.asarray(data['means'],float);sc=np.asarray(data['scales'],float);q=np.asarray(data['quats'],float);n=np.asarray(data['normal'],float)
    if p.ndim!=2 or p.shape[1]!=3 or not len(p) or sc.shape!=p.shape or n.shape!=p.shape or q.shape!=(len(p),4) or not np.isfinite(np.column_stack((p,sc,q,n))).all() or (p[:,2]<=0).any() or (sc<=0).any() or (np.abs(np.linalg.norm(q,axis=1)-1)>.001).any() or (np.abs(np.linalg.norm(n,axis=1)-1)>.001).any():raise ValueError('invalid surface primitive')
    R=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()
    dot=np.sum(R[:,:,2]*n,axis=1)
    if (np.abs(dot)<.999).any():raise ValueError('surface normal/frame mismatch')
    R[:, :, 1:]*=np.where(dot<0,-1.,1.)[:,None,None]
    D=R[:,:,:2]*sc[:,None,:2]
    center=(project(p,Kp)+.5)/wh
    J=(projection_jacobian(p,Kp)@D)/wh[None,:,None]
    # Probe perspective error throughout the finite tangent footprint, not just center.
    t=np.linspace(0,2*np.pi,16,endpoint=False)
    probes=3.5*np.stack((np.cos(t),np.sin(t)),axis=1)
    errors=[]
    for i in range(0,len(p),32768):
        sl=slice(i,i+32768); xyz=p[sl,None,:]+np.einsum('nij,kj->nki',D[sl],probes)
        if (xyz[...,2]<=0).any():raise ValueError('tangent support behind source camera')
        exact=project(xyz,Kp);approx=(center[sl,None,:]+np.einsum('nij,kj->nki',J[sl],probes))*wh-.5
        errors.append(np.max(np.linalg.norm(exact-approx,axis=-1),axis=1))
    e=np.concatenate(errors)
    return dict(uv_center=center,uv_jacobian=J,frame=R,tangent_sigma_world=D,affine_probe_error_px=e,photo_K=Kp,grid_from_photo=A)


def normal_local(world_normals, frame, *, max_angle=45.):
    """Convert valid camera normals into oriented per-surface frame. No axis guess.
    Sign alignment handles opposite normal conventions, not arbitrary axis swaps.
    """
    n=np.asarray(world_normals,float);R=np.asarray(frame,float)
    if n.shape[-1]!=3 or R.shape[-2:]!=(3,3) or not 0<max_angle<90:raise ValueError('invalid normal contract')
    l=np.linalg.norm(n,axis=-1); ok=np.isfinite(n).all(-1)&(l>1e-8)
    unit=np.divide(n,l[...,None],out=np.zeros_like(n),where=ok[...,None])
    q=np.einsum('...ji,...j->...i',R,unit);q=np.where((q[...,2]<0)[...,None],-q,q)
    ok &= q[...,2]>=np.cos(np.deg2rad(max_angle))
    return np.where(ok[...,None],q,np.array([0.,0.,1.])),ok


def sample_photo(points, local_st, mapping, row, rgb, native_core, z, core, *, affine=False, normals=None, jump=.035):
    """Sample texture for actual ray/plane intersections, reject hidden/invalid source taps.
    Affine UV may only sample the same supported depth sheet; fallback is caller's job.
    """
    points=np.asarray(points,float); st=np.asarray(local_st,float)
    Kp=mapping['photo_K']; A=mapping['grid_from_photo']; h,w=rgb.shape[:2]
    exact=project(points,Kp)
    uv=(mapping['uv_center'][row]+st@mapping['uv_jacobian'][row].T)*[w,h]-.5 if affine else exact
    g=uv@A[:2,:2].T+A[:2,2]
    zg,ok=strict_sample(z,core,g,inverse_depth=True,jump=jump)
    # Source visibility/depth consistency (heuristic, not independent ground truth).
    ok &= np.isfinite(points).all(-1)&(points[...,2]>0)&(np.abs(zg-points[...,2])<=jump*np.maximum(zg,1e-12))
    c,valid=strict_sample(rgb,native_core,uv);ok &= valid
    result=dict(rgb=np.where(ok[...,None],c,0),valid=ok,uv_px=uv)
    if normals is not None:
        n,ng=strict_sample(normals,core,g)
        local,lg=normal_local(n,mapping['frame'][row]); good=ok&ng&lg
        result.update(normal_local=np.where(good[...,None],local,[0.,0.,1.]),normal_valid=good)
    return result

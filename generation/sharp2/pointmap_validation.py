"""Validate XYZ against declared pixel correspondence before discarding X/Y."""
import numpy as np
from camera_contract import intrinsics


def implicit_camera(uv, q, reference_K, shape):
    """Fixed-XYZ camera hypothesis only. No axial shift or metric calibration.
    Fit on alternating spatial tiles, report on held-out tiles.
    """
    from scipy.optimize import least_squares
    h,w=shape; diag=float(np.hypot(w,h)); ray=q[:,:2]/q[:,2:]
    if not np.isfinite(ray).all():return dict(status='invalid_rays',auto_applied=False)
    cells=np.floor(uv/np.array([w,h])*8).astype(int)
    train=(cells.sum(1)%2)==0; test=~train
    result=dict(status='insufficient_spatial_support',auto_applied=False,train_samples=int(train.sum()),holdout_samples=int(test.sum()))
    if min(train.sum(),test.sum())<64:return result
    # Reject narrow strips and degenerate viewing-angle distributions.
    for mask in (train,test):
        if np.any(np.diff(np.quantile(uv[mask],[.05,.95],axis=0),axis=0)<.1*np.array([w,h])) or np.any(np.diff(np.quantile(ray[mask],[.05,.95],axis=0),axis=0)<1e-4):return result
    skew=reference_K[0,1]
    def errors(params,mask):
        fx,fy,cx,cy=params*diag
        r=ray[mask]; predicted=np.stack((fx*r[:,0]+skew*r[:,1]+cx,fy*r[:,1]+cy),axis=1)
        return (predicted-uv[mask])/diag
    initial=np.array([reference_K[0,0],reference_K[1,1],reference_K[0,2],reference_K[1,2]])/diag
    fit_ids=np.flatnonzero(train); fit_ids=fit_ids[np.linspace(0,len(fit_ids)-1,min(4096,len(fit_ids)),dtype=int)]
    result['fit_samples']=len(fit_ids)
    result['skew_fixed_px']=float(skew)
    try:
        fit=least_squares(lambda p:errors(p,fit_ids).ravel(),initial,bounds=([1e-12,1e-12,-np.inf,-np.inf],[np.inf]*4),loss='soft_l1',f_scale=.002,max_nfev=100)
    except (ValueError, FloatingPointError, np.linalg.LinAlgError):return dict(result,status='fit_failed')
    if not fit.success or not np.isfinite(fit.x).all():return dict(result,status='fit_failed')
    fx,fy,cx,cy=fit.x*diag
    k=np.array([[fx,skew,cx],[0,fy,cy],[0,0,1.]])
    def summary(params):
        med,p95=np.quantile(np.linalg.norm(errors(params,test),axis=1)*diag,[.5,.95])
        return dict(median_px=float(med),p95_px=float(p95))
    return dict(result,status='diagnostic_fit',intrinsics=k.tolist(),reference_holdout=summary(initial),candidate_holdout=summary(fit.x),relative_fx=float(fx/reference_K[0,0]-1),relative_fy=float(fy/reference_K[1,1]-1))


def reprojection_report(points, alpha, rgb_shape, rgb_to_map, axes, K, *, max_samples=65536):
    p=np.asarray(points); a=np.asarray(alpha); t=np.asarray(rgb_to_map,dtype=float); r=np.asarray(axes,dtype=float)
    if p.ndim!=3 or p.shape[-1]!=3 or a.shape!=p.shape[:2]:raise ValueError('Invalid pointmap/alpha shape')
    if t.shape!=(2,3) or not np.isfinite(t).all() or abs(np.linalg.det(t[:,:2]))<1e-10:raise ValueError('Invalid pixel transform')
    if r.shape!=(3,3) or not np.allclose(r@r.T,np.eye(3),atol=1e-6):raise ValueError('Invalid camera axes')
    h,w=rgb_shape; k=intrinsics(K)
    if min(h,w)<=0 or max_samples<128:raise ValueError('Invalid validation budget or grid')
    # Deterministic evenly spaced sample of the native grid; never allocate UHD XYZ copies.
    ids=np.linspace(0,p.shape[0]*p.shape[1]-1,min(max_samples,p.shape[0]*p.shape[1]),dtype=np.int64)
    y,x=np.unravel_index(ids,p.shape[:2]); q=p[y,x].astype(np.float64)@r.T
    uv=(np.stack([x,y],axis=-1)-t[:,2])@np.linalg.inv(t[:,:2]).T
    valid=np.isfinite(q).all(1)&(q[:,2]>0)&(a[y,x]>.8)&(uv[:,0]>=0)&(uv[:,0]<=w-1)&(uv[:,1]>=0)&(uv[:,1]<=h-1)
    n=int(valid.sum()); diag=float(np.hypot(w,h)); report=dict(samples=int(len(ids)),valid_samples=n,reference_hw=[h,w],threshold_median_fraction=.005,threshold_p95_fraction=.02,accepted=False)
    if n<128:return dict(report,reason='insufficient support')
    uv=uv[valid]; q=q[valid]; pred=q@k.T; pred=pred[:,:2]/pred[:,2:]
    error=np.linalg.norm(pred-uv,axis=1)
    if not np.isfinite(error).all():return dict(report,reason='nonfinite reprojection')
    median,p95=np.quantile(error,[.5,.95])
    accepted=bool(median<=.005*diag and p95<=.02*diag)
    return dict(report,median_px=float(median),p95_px=float(p95),median_fraction=float(median/diag),p95_fraction=float(p95/diag),accepted=accepted,reason='compatible projection' if accepted else 'camera or pointmap mismatch',implicit_camera=implicit_camera(uv,q,k,(h,w)))

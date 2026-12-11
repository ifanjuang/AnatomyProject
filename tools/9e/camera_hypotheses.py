"""Intrinsic-only diagnostics on fixed XYZ, identical samples and spatial holdout."""
import numpy as np
from scipy.optimize import least_squares


def fit_intrinsics(q, uv, K, train, test, fit_ids, hw):
    q, uv, K = (np.asarray(x, dtype=np.float64) for x in (q, uv, K))
    train, test, ids = np.asarray(train, bool), np.asarray(test, bool), np.asarray(fit_ids, int)
    h,w=hw; diag=float(np.hypot(w,h)); ray=q[:,:2]/q[:,2:]
    if np.any(train&test) or not np.all(train[ids]) or not np.isfinite(ray).all() or np.any(q[:,2]<=0):
        raise ValueError('invalid intrinsic fit samples')
    def stats(e):
        med,p95=np.quantile(e,[.5,.95]);return dict(median=float(med),p95=float(p95))
    results={}
    for mode,initial,low,high in (
        ('focal_only',[0.],[-np.log(10.)],[np.log(10.)]),
        ('focal_and_center',[0.,0.,0.],[-np.log(10.),-1.,-1.],[np.log(10.),1.,1.]),
        ('independent_fx_fy_center',[0.,0.,0.,0.],[-np.log(10.),-np.log(10.),-1.,-1.],[np.log(10.),np.log(10.),1.,1.])):
        def matrix(x):
            k=K.copy()
            k[0,0]*=np.exp(x[0]);k[1,1]*=np.exp(x[1] if len(x)==4 else x[0])
            if len(x)>1:k[:2,2]+=np.asarray(x[-2:])*[w,h]
            return k
        def errors(x,selection):
            k=matrix(x); r=ray[selection];return (r@k[:2,:2].T+k[:2,2]-uv[selection])/diag
        fit=least_squares(lambda x:errors(x,ids).ravel(),initial,bounds=(low,high),loss='soft_l1',f_scale=.002,max_nfev=100)
        row=dict(status='fit_failed',auto_applied=False,geometry_unchanged=True,metric_validated=False,
                 independent_view_validated=False,parameters=len(initial),holdout_projection_compatible=False)
        if fit.success and np.isfinite(fit.x).all():
            k=matrix(fit.x); s=stats(np.linalg.norm(errors(fit.x,test),axis=1)*diag)
            singular=np.linalg.svd(fit.jac,compute_uv=False)
            cond=float(singular[0]/singular[-1]) if singular[-1]>0 else None
            boundary=bool(np.any(fit.active_mask!=0))
            row.update(status='diagnostic_fit',intrinsics=k.tolist(),heldout_reprojection_px=s,
                       train_reprojection_px=stats(np.linalg.norm(errors(fit.x,train),axis=1)*diag),
                       relative_fx=float(k[0,0]/K[0,0]-1),relative_fy=float(k[1,1]/K[1,1]-1),
                       fit_jacobian_condition=cond,boundary_hit=boundary,
                       holdout_projection_compatible=bool(not boundary and cond is not None and cond<1e6 and s['median']<=.005*diag and s['p95']<=.02*diag))
        results[mode]=row
    return results

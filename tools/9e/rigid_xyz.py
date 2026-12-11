"""Diagnostic rigid XYZ-to-pixel fit, with fixed camera and spatial holdout.
No shape change, geometry publication or independent camera validation.
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def fit_rigid(q, uv, dp, K, train, test, fit_ids, translation, diag):
    q, uv, dp, K = (np.asarray(x, dtype=np.float64) for x in (q, uv, dp, K))
    train, test = np.asarray(train, bool), np.asarray(test, bool)
    fit_ids = np.asarray(fit_ids, int)
    if np.any(train & test) or not np.all(train[fit_ids]):
        raise ValueError('rigid fit/holdout overlap')
    unit = float(np.median(q[train, 2]))
    center = np.median(q[train], axis=0)
    if not np.isfinite(unit) or unit <= 0:
        raise ValueError('invalid rigid normalization')
    x = (q-center)/unit
    initial = np.r_[np.zeros(3), (center+translation)/unit]
    def transformed(params, ids):
        return x[ids] @ Rotation.from_rotvec(params[:3]).as_matrix().T + params[3:]
    def residual(params):
        qq = transformed(params, fit_ids)
        z = qq[:, 2]
        pred = qq @ K.T
        repro = (pred[:, :2]/np.maximum(z[:, None], 1e-4)-uv[fit_ids])/diag
        # Keep the objective finite while rejecting any nonpositive final depth.
        return np.c_[repro, 100*np.maximum(1e-4-z, 0)].ravel()
    opt = least_squares(residual, initial, loss='soft_l1', f_scale=.002, max_nfev=150)
    result = dict(optimizer_success=bool(opt.success), nfev=int(opt.nfev),
                  holdout_projection_compatible=False, geometry_published=False,
                  metric_validated=False, independent_view_validated=False)
    if not opt.success or not np.isfinite(opt.x).all():
        return dict(result, status='optimizer_rejected')
    R = Rotation.from_rotvec(opt.x[:3]).as_matrix()
    t = opt.x[3:]*unit-R@center
    qq = q@R.T+t
    z = qq[:, 2]
    result.update(rotation=R.tolist(), translation_xyz_model_units=t.tolist(),
                  rotation_deg=float(np.degrees(Rotation.from_matrix(R).magnitude())),
                  rotation_det=float(np.linalg.det(R)),
                  rotation_preserves_shape=True,
                  train_nonpositive=int(np.sum(z[train]<=0)),
                  holdout_nonpositive=int(np.sum(z[test]<=0)))
    if not np.isfinite(qq).all() or np.any(z<=0):
        return dict(result, status='cheirality_rejected')
    def stats(e):
        a,b = np.quantile(e, [.5,.95])
        return dict(median=float(a),p95=float(b))
    pred = qq@K.T
    e = np.linalg.norm(pred[:, :2]/pred[:, 2:]-uv, axis=1)
    if not np.isfinite(e).all():
        return dict(result,status='projection_rejected')
    result['train_reprojection_px']=stats(e[train])
    result['heldout_reprojection_px']=s=stats(e[test])
    result['holdout_projection_compatible']=bool(s['median']<=.005*diag and s['p95']<=.02*diag)
    common = np.isfinite(dp)&(dp>0)
    tr,te = train&common,test&common
    result.update(dp2_common_train=int(tr.sum()),dp2_common_holdout=int(te.sum()))
    if min(tr.sum(),te.sum())>=128:
        scale=float(np.exp(np.median(np.log(dp[tr])-np.log(z[tr]))))
        result['dp2_relative_scale_fit_train']=scale
        result['dp2_holdout_abs_log_depth_error']=stats(np.abs(np.log(dp[te])-np.log(z[te])-np.log(scale)))
    return dict(result,status='diagnostic_complete')

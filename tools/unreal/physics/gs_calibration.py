"""Conservative same-image depth registration; no GS geometry is rewritten.
Depths are positive camera Z in meters, sampled on the same pixel grid.
Target depth must already include the final metric scale lock.
"""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Calibration:
    accepted: bool
    mode: str
    scale: float
    rotation: np.ndarray
    translation: np.ndarray
    reports: dict


def calibrate(source_z, target_z, source_K, target_K, confidence, regions, *,
              max_error_m, max_reprojection_px, min_confidence=.7,
              block=16, min_samples=64, scale_limits=(.25,4.),
              max_rotation_deg=10., max_translation_m=.15):
    from gs_correspondence import camera, project
    from sphysics.workers.geometry_alignment import robust_similarity
    a,b,w,r=np.asarray(source_z,float),np.asarray(target_z,float),np.asarray(confidence,float),np.asarray(regions)
    K0,K1=camera(source_K),camera(target_K)
    if a.ndim!=2 or b.shape!=a.shape or w.shape!=a.shape or r.shape!=a.shape or r.dtype.kind not in 'iu':
        raise ValueError('Expected aligned depth, confidence and region rasters')
    if not np.isfinite(w).all() or np.any((w<0)|(w>1)):
        raise ValueError('Invalid confidence')
    if not (np.isfinite(max_error_m) and max_error_m>0 and np.isfinite(max_reprojection_px) and max_reprojection_px>0 and 0<=min_confidence<=1 and type(block) is int and block>=2 and type(min_samples) is int and min_samples>=8 and 0<scale_limits[0]<=1<=scale_limits[1]<np.inf and 0<=max_rotation_deg<=180 and np.isfinite(max_translation_m) and max_translation_m>=0):
        raise ValueError('Invalid calibration policy')
    valid=np.isfinite(a)&np.isfinite(b)&(a>0)&(b>0)&(w>=min_confidence)&(w>0)&(r>0)
    v,u=np.nonzero(valid); uv=np.column_stack((u,v)); weights=w[v,u]; labels=r[v,u]
    def lift(z,K):
        return np.column_stack(((uv-K[:2,2])/np.diag(K)[:2],np.ones(len(u))))*z[v,u,None]
    x,y=lift(a,K0),lift(b,K1)
    # Hold out complete spatial blocks, not adjacent individual pixels.
    test=((u//block+2*(v//block))%4)==0; train=~test
    identity=np.eye(3); zero=np.zeros(3); reports={}
    def reject(): return Calibration(False,'rejected',1.,identity,zero,reports)
    if train.sum()<min_samples or test.sum()<min_samples or len(np.unique((v[test]//block)*(1+a.shape[1]//block)+u[test]//block))<2:
        reports['reason']='insufficient_spatial_support'; return reject()
    # Robust camera-origin scale, preserves original rays.
    ratios=b[v[train],u[train]]/a[v[train],u[train]]
    order=np.argsort(ratios); cumulative=np.cumsum(weights[train][order]); s=float(ratios[order[np.searchsorted(cumulative,cumulative[-1]*.5)]])
    candidates=[('scale',s,identity,zero)]
    # Reuse the existing proper similarity fitter; reject rank-one geometry.
    if np.linalg.matrix_rank(x[train]-x[train].mean(axis=0))>=2:
        try:
            ss,R,t,_,_=robust_similarity(x[train],y[train],weights[train],np,iterations=12)
            candidates.append(('similarity',ss,R,t))
        except (RuntimeError, ValueError, np.linalg.LinAlgError):
            reports['similarity']={'accepted':False,'reason':'fit_failed'}
    best=None
    for name,s,R,t in candidates:
        pred=s*(x[test]@R.T)+t; err=np.linalg.norm(pred-y[test],axis=1); px=np.linalg.norm(project(pred,K1)-uv[test],axis=1)
        angle=float(np.degrees(np.arccos(np.clip((np.trace(R)-1)*.5,-1,1))))
        region_reports={}; region_ok=True
        for label in np.unique(labels):
            mask=labels[test]==label; total=int(np.sum(labels==label)); n=int(mask.sum())
            # Regions with inadequate holdout evidence are explicitly unqualified.
            if n<8:
                region_reports[int(label)]={'count':n,'total':total,'qualified':False}; region_ok=False; continue
            e=float(np.quantile(err[mask],.9)); p=float(np.quantile(px[mask],.9)); ok=e<=max_error_m and p<=max_reprojection_px
            region_reports[int(label)]={'count':n,'total':total,'p90_m':e,'p90_px':p,'qualified':ok}; region_ok &= ok
        e=float(np.quantile(err,.9)); p=float(np.quantile(px,.9))
        ok=bool(np.isfinite(pred).all() and np.all(pred[:,2]>0) and scale_limits[0]<=s<=scale_limits[1] and angle<=max_rotation_deg and np.linalg.norm(t)<=max_translation_m and e<=max_error_m and p<=max_reprojection_px and region_ok)
        reports[name]={'accepted':ok,'p90_m':e,'p90_px':p,'rotation_deg':angle,'translation_m':float(np.linalg.norm(t)),'regions':region_reports,'train_count':int(train.sum()),'test_count':int(test.sum())}
        score=max(e/max_error_m,p/max_reprojection_px)
        # Require a meaningful absolute improvement in normalized validation error, too.
        if ok and (best is None or (score<.8*best[0] and best[0]-score>=.01)): best=(score,name,s,R,t)
    if best is None:
        reports['reason']='validation_failed'; return reject()
    _,name,s,R,t=best
    return Calibration(True,name,float(s),R,t,reports)

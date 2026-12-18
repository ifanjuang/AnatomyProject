"""Read-only fixed-camera Pointmap diagnostic. No inference or geometry publication.
Compare raw XYZ and a rigid translation (preserves all pairwise distances).
Fit and score on disjoint spatial tiles. DP2 agreement is not metric truth.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from scipy.optimize import least_squares


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def quantiles(x):
    a,b=np.quantile(x,[.5,.95])
    return {'median':float(a),'p95':float(b)}


def diagnose(points, alpha, depth, K, *, max_samples=65536, rigid=False, camera_hypotheses=False):
    p=np.asarray(points); a=np.asarray(alpha); d=np.asarray(depth); K=np.asarray(K,float)
    require(p.ndim==3 and p.shape[-1]==3 and a.shape==d.shape==p.shape[:2], 'raster mismatch')
    require(K.shape==(3,3) and np.isfinite(K).all() and np.allclose(K[2],[0,0,1]) and K[0,0]>0 and K[1,1]>0 and abs(K[1,0])<1e-10,'invalid K')
    require(np.isfinite(a).all() and ((a>=0)&(a<=1)).all(),'invalid alpha')
    h,w=a.shape; diag=float(np.hypot(w,h)); stride=max(1,int(np.ceil(np.sqrt(h*w/max_samples))))
    while int(np.ceil(h/stride))*int(np.ceil(w/stride))>max_samples:stride+=1
    y,x=np.mgrid[0:h:stride,0:w:stride]; y,x=y.ravel(),x.ravel()
    q=p[y,x].astype(float); dp=d[y,x].astype(float); fg=a[y,x]>.8
    good=fg & np.isfinite(q).all(1) & (q[:,2]>0)
    uv=np.column_stack((x,y))[good].astype(float); q=q[good]; dp=dp[good]
    require(len(q)>=256,'insufficient positive foreground samples')
    tiles=np.floor(uv/np.array([w,h])*8).astype(int); train=tiles.sum(1)%2==0; test=~train
    for mask in (train,test):
        require(mask.sum()>=128 and np.all(np.ptp(np.quantile(uv[mask],[.05,.95],axis=0),axis=0)>=.1*np.array([w,h])),'insufficient spatial support')
    q0=q[train]; ray=np.column_stack((uv,np.ones(len(uv))))@np.linalg.inv(K).T
    # Linear initialization in camera rays; translation only, no scale/shear.
    r=ray[train]; M=np.zeros((len(r)*2,3)); M[0::2,0]=1; M[1::2,1]=1; M[0::2,2]=-r[:,0]; M[1::2,2]=-r[:,1]
    b=(r[:,:2]*q0[:,2:]-q0[:,:2]).ravel()
    t0,_,rank,_=np.linalg.lstsq(M,b,rcond=None); require(rank==3,'degenerate translation')
    unit=float(np.median(q0[:,2])); lower=-float(q0[:,2].min())+unit*1e-4; t0[2]=max(t0[2],lower+unit*1e-3)
    fit_ids=np.flatnonzero(train); fit_ids=fit_ids[np.linspace(0,len(fit_ids)-1,min(4096,len(fit_ids)),dtype=int)]
    def errors(t,ids):
        qq=q[ids]+t; pred=qq@K.T
        return (pred[:,:2]/pred[:,2:]-uv[ids])/diag
    fit=least_squares(lambda x:errors(x*unit,fit_ids).ravel(),t0/unit,bounds=([-np.inf,-np.inf,lower/unit],[np.inf]*3),loss='soft_l1',f_scale=.002,max_nfev=100)
    require(fit.success and np.isfinite(fit.x).all(),'translation optimization failed')
    def score(t):
        z=q[:,2]+t[2]; bad=z[test]<=0
        result={'translation_xyz_model_units':t.tolist(),'holdout_nonpositive':int(bad.sum()),'translation_preserves_shape':True,'holdout_projection_compatible':False}
        if bad.any():return result
        e=np.linalg.norm(errors(t,np.flatnonzero(test)),axis=1)*diag; s=quantiles(e)
        result['heldout_reprojection_px']=s
        result['holdout_projection_compatible']=bool(s['median']<=.005*diag and s['p95']<=.02*diag)
        common=(z>0)&np.isfinite(dp)&(dp>0); tr=train&common; te=test&common
        result['dp2_common_train']=int(tr.sum());result['dp2_common_holdout']=int(te.sum())
        if min(tr.sum(),te.sum())>=128:
            scale=float(np.exp(np.median(np.log(dp[tr])-np.log(z[tr]))))
            result['dp2_relative_scale_fit_train']=scale
            result['dp2_holdout_abs_log_depth_error']=quantiles(np.abs(np.log(dp[te])-np.log(z[te])-np.log(scale)))
        return result
    result = {'sampled_foreground':int(fg.sum()),'valid_xyz':len(q),'train':int(train.sum()),'holdout':int(test.sum()),'fit_samples':len(fit_ids),'K_unchanged':K.tolist(),'raw':score(np.zeros(3)),'translated':score(fit.x*unit),'metric_validated':False,'independent_view_validated':False,'geometry_published':False}
    if camera_hypotheses:
        from camera_hypotheses import fit_intrinsics
        result['camera_hypotheses']=fit_intrinsics(q,uv,K,train,test,fit_ids,(h,w))
    if rigid or camera_hypotheses:
        from rigid_xyz import fit_rigid
        result['rigid']=fit_rigid(q,uv,dp,K,train,test,fit_ids,fit.x*unit,diag)
    return result


def run(repo, point_report, dp2_report, output, *, rigid=False, camera_hypotheses=False):
    repo=Path(repo).resolve(strict=True); sys.path.insert(0,str(repo))
    pr,dr=map(lambda p:Path(p).resolve(strict=True),(point_report,dp2_report)); out=Path(output).resolve()
    ph,dh=digest(pr),digest(dr); p,d=read(pr),read(dr)
    require(p['schema']=='sharp2.9e.pointmap_batch/1' and d['schema']=='sharp2.9e.evidence_batch/1' and d['stage']=='dp2' and d['execute'] is True,'wrong reports')
    require(bool(p['cases']), 'at least one case required')
    require(set(p['cases'])<=set(d['cases']),'missing DP2 cases')
    from hd_context import load
    from source_adapters import sapiens_input_contract
    from metric_artifacts import atomic_manifest
    from prepare_9e_binding import sealed_npz
    protected=[repo,pr.parent,dr.parent]
    for key,v in p['cases'].items():
        protected.extend([Path(v['context']).resolve(),Path(v['artifact']).resolve().parent,Path(d['cases'][key]['artifact']).resolve().parent])
    require(not out.exists() and all(not out.is_relative_to(x) for x in protected),'new output outside inputs required')
    out.mkdir(parents=True)
    result={'schema':'sharp2.9e.pointmap_align_diagnostic/1','pointmap_report_sha256':ph,'dp2_report_sha256':dh,'cases':{},'axes_independently_validated':False,'metric_validated':False,'F_ready':False,'geometry_published':False}
    for key,v in p['cases'].items():
        print(key,flush=True)
        try:
            e=d['cases'][key]; require(e['status']=='evidence_ready' and e['returncode']==0 and v['returncode']==0,'inference not complete')
            ctx=Path(v['context']).resolve(); require(ctx==Path(e['context']).resolve(),'context mismatch')
            r,image,K=load(ctx); ch=digest(ctx/'context.json'); ih=digest(image)
            require(ch==v['context_sha256'] and ch==e['report']['context_sha256'] and ih==e['report']['rgb_sha256'],'context seal mismatch')
            require(not out.is_relative_to(Path(r['job']).resolve()),'output inside job')
            raw,dep=map(Path,(v['artifact'],e['artifact'])); rh,zh=digest(raw),digest(dep)
            require(rh==v['artifact_sha256'] and zh==e['artifact_sha256'],'artifact changed')
            dp_path,dp_rep=sealed_npz(dep.parent,'sharp2.hd_evidence/1','dp2');require(dp_path.resolve()==dep.resolve() and dp_rep==e['report'],'DP2 seal mismatch')
            with np.load(raw,allow_pickle=False) as a,np.load(dep,allow_pickle=False) as b:
                require(str(a['image_sha256'].item())==ih and str(a['mask_sha256'].item())==v['mask_sha256'] and str(a['model_id'].item())==p['model'] and str(a['model_revision'].item())==p['revision'],'pointmap provenance mismatch')
                require(np.array_equal(a['axes'],p['axes_hypothesis']) and np.array_equal(a['rgb_to_map'],[[1,0,0],[0,1,0]]),'unexpected axes or grid')
                scale,contract=sapiens_input_contract(a); require(scale==1 and contract['pointmap_stage']=='metric_postprocessed','unexpected pointmap scale')
                require(str(b['context_sha256'].item())==ch and str(b['image_sha256'].item())==ih and np.allclose(b['reference_intrinsics'],K,rtol=0,atol=1e-8),'DP2 camera mismatch')
                q=a['points']@a['axes'].T
                require(q.shape[:2]==tuple(r['target_hw']),'pointmap raster mismatch')
                row=diagnose(q,a['alpha'],b['depth'],K,rigid=rigid,camera_hypotheses=camera_hypotheses)
                if camera_hypotheses: row['camera_provenance']=dict(native_K=r['native_K'],grid_transformed_K=r['grid_transformed_K'],reference_K=K.tolist(),target_hw=r['target_hw'],dp2_focal_input_px=float(K[0,0]),dp2_focal_output_px=float(b['focal_px'].item()),dp2_focal_was_supplied=True)
            require(digest(raw)==rh and digest(dep)==zh and digest(image)==ih and digest(ctx/'context.json')==ch,'source changed')
            row['status']='diagnostic_complete';row['pointmap_sha256']=rh;row['dp2_sha256']=zh
        except Exception as exc:
            row={'status':'blocked','error':f'{type(exc).__name__}: {exc}'}
        result['cases'][key]=row;print(row['status'],row.get('error',''),flush=True);atomic_manifest(out/'alignment-report.json',result)
    require(digest(pr)==ph and digest(dr)==dh,'report changed')
    result['status']='complete' if all(x['status']=='diagnostic_complete' for x in result['cases'].values()) else 'partial_or_blocked';atomic_manifest(out/'alignment-report.json',result)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',required=True);p.add_argument('--point-report',required=True);p.add_argument('--dp2-report',required=True);p.add_argument('--output',required=True);p.add_argument('--rigid',action='store_true');p.add_argument('--camera-hypotheses',action='store_true');a=p.parse_args();r=run(a.repo,a.point_report,a.dp2_report,a.output,rigid=a.rigid,camera_hypotheses=a.camera_hypotheses);print('Report:',Path(a.output)/'alignment-report.json');raise SystemExit(0 if r['status']=='complete' else 1)

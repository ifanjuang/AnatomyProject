"""Recover a metric relative camera translation from VGGT rotation/translation direction.

The scale is solved from RoMa correspondences + metric Depth Pro 2 anchor depths, then
independently checked against the candidate DP2 depth. No VGGT depth values are used as
metric observations.
"""
from __future__ import annotations
import argparse,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from vggt_geometry import load_geometry,relative_camera


def _depth(path,metric_scale=1.0):
    metric_scale=float(metric_scale)
    if not math.isfinite(metric_scale) or metric_scale<=0:raise ValueError('invalid metric scale')
    with np.load(path) as f:
        d=np.asarray(f['depth'],np.float32)*metric_scale;focal=float(f['focallength_px'])
    if d.ndim!=2 or not math.isfinite(focal) or focal<=0:raise ValueError('invalid DP2 depth artifact')
    return d,focal


def _bilinear(d,xy):
    h,w=d.shape;p=np.asarray(xy,float);x=p[:,0];y=p[:,1];valid=np.isfinite(x)&np.isfinite(y)&(x>=0)&(y>=0)&(x<=w-1)&(y<=h-1)
    x0=np.floor(np.clip(x,0,w-1)).astype(int);y0=np.floor(np.clip(y,0,h-1)).astype(int);x1=np.minimum(x0+1,w-1);y1=np.minimum(y0+1,h-1)
    wx=np.clip(x-x0,0,1);wy=np.clip(y-y0,0,1)
    vals=(1-wx)*(1-wy)*d[y0,x0]+wx*(1-wy)*d[y0,x1]+(1-wx)*wy*d[y1,x0]+wx*wy*d[y1,x1]
    valid &= np.isfinite(vals)&(vals>0);return vals,valid


def _to_grid(kpts,native_size,grid_shape):
    w0,h0=native_size;h,w=grid_shape;p=np.asarray(kpts,float).copy();p[:,0]=(p[:,0]+.5)*w/w0-.5;p[:,1]=(p[:,1]+.5)*h/h0-.5;return p


def solve(anchor_image,candidate_image,anchor_depth_npz,candidate_depth_npz,roma_dense_npz,vggt_geometry_npz,anchor_index,candidate_index,
          min_matches=30,max_reproj_px=3.,max_depth_rel=.18,anchor_metric_scale=1.0,candidate_metric_scale=1.0):
    da,fa=_depth(anchor_depth_npz,anchor_metric_scale);db,fb=_depth(candidate_depth_npz,candidate_metric_scale)
    with Image.open(anchor_image) as im:sa=im.size
    with Image.open(candidate_image) as im:sb=im.size
    with np.load(roma_dense_npz) as f:
        ka=np.asarray(f['kpts_anchor'],float);kb=np.asarray(f['kpts_candidate'],float);weights=np.asarray(f['weights'],float);inlier=np.asarray(f['inlier']).astype(bool)
    if ka.shape!=kb.shape or ka.ndim!=2 or ka.shape[1]!=2:raise ValueError('invalid RoMa matches')
    ids=inlier&np.isfinite(ka).all(1)&np.isfinite(kb).all(1)&np.isfinite(weights)&(weights>0)
    ka=ka[ids];kb=kb[ids];weights=np.clip(weights[ids],1e-4,1)
    if len(ka)<min_matches:return {'accepted':False,'reason':'insufficient_dense_inliers','matches':len(ka)}
    ka_d=_to_grid(ka,sa,da.shape);kb_d=_to_grid(kb,sb,db.shape)
    za,va=_bilinear(da,ka_d);zb,vb=_bilinear(db,kb_d);valid=va&vb
    ka_d=ka_d[valid];kb_d=kb_d[valid];za=za[valid];zb=zb[valid];weights=weights[valid]
    if len(za)<min_matches:return {'accepted':False,'reason':'insufficient_valid_depth_matches','matches':len(za)}
    ca=np.array([(da.shape[1]-1)/2,(da.shape[0]-1)/2]);cb=np.array([(db.shape[1]-1)/2,(db.shape[0]-1)/2])
    Xa=np.column_stack(((ka_d[:,0]-ca[0])*za/fa,(ka_d[:,1]-ca[1])*za/fa,za))
    u=(kb_d[:,0]-cb[0])/fb;v=(kb_d[:,1]-cb[1])/fb
    g=load_geometry(vggt_geometry_npz);R,t=relative_camera(g['extrinsics'][anchor_index],g['extrinsics'][candidate_index]);Y=Xa@R.T
    Ax=t[0]-u*t[2];Bx=u*Y[:,2]-Y[:,0];Ay=t[1]-v*t[2];By=v*Y[:,2]-Y[:,1]
    A=np.concatenate((Ax,Ay));B=np.concatenate((Bx,By));W=np.concatenate((weights,weights));ok=np.isfinite(A)&np.isfinite(B)&(np.abs(A)>1e-8)
    est=B[ok]/A[ok];pos=np.isfinite(est)&(est>0);est=est[pos];Aw=A[ok][pos];Bw=B[ok][pos];Ww=W[ok][pos]
    if len(est)<min_matches:return {'accepted':False,'reason':'degenerate_translation_scale','equations':len(est)}
    med=float(np.median(est));mad=float(np.median(np.abs(est-med)));tol=max(3*1.4826*mad,.05*med,1e-9);rob=np.abs(est-med)<=tol
    if rob.sum()<min_matches:return {'accepted':False,'reason':'unstable_translation_scale','equations':int(rob.sum())}
    s=float(np.sum(Ww[rob]*Aw[rob]*Bw[rob])/np.sum(Ww[rob]*Aw[rob]*Aw[rob]));
    if not math.isfinite(s) or s<=0:return {'accepted':False,'reason':'invalid_translation_scale'}
    rel_mad=float(mad/max(med,1e-9));tm=s*t;Xb=Y+tm
    goodz=Xb[:,2]>1e-8;pred=np.empty_like(kb_d);pred[:,0]=fb*Xb[:,0]/np.maximum(Xb[:,2],1e-8)+cb[0];pred[:,1]=fb*Xb[:,1]/np.maximum(Xb[:,2],1e-8)+cb[1]
    err=np.linalg.norm(pred-kb_d,axis=1);reproj=goodz&np.isfinite(err)&(err<=max_reproj_px);reproj_ratio=float(reproj.mean());med_err=float(np.median(err[reproj])) if reproj.any() else None
    depth_rel=np.abs(Xb[:,2]-zb)/np.maximum(zb,1e-6);depth_ok=goodz&np.isfinite(depth_rel)&(depth_rel<=max_depth_rel);depth_ratio=float(depth_ok.mean());med_depth=float(np.median(depth_rel[goodz&np.isfinite(depth_rel)])) if (goodz&np.isfinite(depth_rel)).any() else None
    accepted=bool(len(za)>=min_matches and rel_mad<=.30 and reproj_ratio>=.60 and depth_ratio>=.55 and med_depth is not None and med_depth<=.12)
    Rt=R.T;anchor_t=-Rt@tm
    return {'accepted':accepted,'translation_scale':s,'relative_mad':rel_mad,'matches':len(za),'reprojection_inlier_ratio':reproj_ratio,'median_reprojection_px':med_err,
            'candidate_depth_consistency_ratio':depth_ratio,'median_candidate_depth_relative_error':med_depth,
            'candidate_from_anchor_R':R.tolist(),'candidate_from_anchor_t_m':tm.tolist(),'anchor_from_candidate_R':Rt.tolist(),'anchor_from_candidate_t_m':anchor_t.tolist(),
            'anchor_metric_scale':float(anchor_metric_scale),'candidate_metric_scale':float(candidate_metric_scale),'note':'Metric translation solved from scaled DP2 anchor depths + RoMa matches; scaled candidate DP2 depth is an independent acceptance check.'}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('anchor_image');p.add_argument('candidate_image');p.add_argument('anchor_depth');p.add_argument('candidate_depth');p.add_argument('roma_dense');p.add_argument('vggt_geometry');p.add_argument('output');p.add_argument('--anchor-index',type=int,default=0);p.add_argument('--candidate-index',type=int,required=True);p.add_argument('--anchor-metric-scale',type=float,default=1.0);p.add_argument('--candidate-metric-scale',type=float,default=1.0);a=p.parse_args(argv)
    r=solve(a.anchor_image,a.candidate_image,a.anchor_depth,a.candidate_depth,a.roma_dense,a.vggt_geometry,a.anchor_index,a.candidate_index,anchor_metric_scale=a.anchor_metric_scale,candidate_metric_scale=a.candidate_metric_scale);Path(a.output).write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');return 0 if r['accepted'] else 2
if __name__=='__main__':raise SystemExit(main())

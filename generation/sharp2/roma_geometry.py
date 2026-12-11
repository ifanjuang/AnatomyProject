"""CPU validation helpers for dense/sampled image correspondences."""
from __future__ import annotations
import math
import numpy as np


def sampson_error(F,k1,k2):
    F=np.asarray(F,dtype=np.float64);a=np.asarray(k1,dtype=np.float64);b=np.asarray(k2,dtype=np.float64)
    if F.shape!=(3,3) or a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=2: raise ValueError('invalid fundamental inputs')
    x1=np.column_stack((a,np.ones(len(a))));x2=np.column_stack((b,np.ones(len(b))))
    Fx1=x1@F.T;Ftx2=x2@F
    num=np.sum(x2*Fx1,axis=1)**2
    den=Fx1[:,0]**2+Fx1[:,1]**2+Ftx2[:,0]**2+Ftx2[:,1]**2
    return np.sqrt(np.divide(num,np.maximum(den,1e-12)))


def fit_fundamental(k1,k2,threshold_px=1.5):
    import cv2
    a=np.asarray(k1,np.float64);b=np.asarray(k2,np.float64)
    if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=2 or len(a)<8:return None,np.zeros(len(a),bool)
    F,mask=cv2.findFundamentalMat(a,b,method=cv2.USAC_MAGSAC,ransacReprojThreshold=float(threshold_px),confidence=.9999,maxIters=10000)
    if F is None or np.asarray(F).shape!=(3,3):return None,np.zeros(len(a),bool)
    m=np.asarray(mask).reshape(-1).astype(bool) if mask is not None else np.zeros(len(a),bool)
    return np.asarray(F,dtype=np.float64),m


def spatial_coverage(points,size,mask=None,cells=8):
    p=np.asarray(points,float);w,h=size
    if mask is not None:p=p[np.asarray(mask,bool)]
    if not len(p):return 0.
    x=np.clip((p[:,0]/max(w,1)*cells).astype(int),0,cells-1);y=np.clip((p[:,1]/max(h,1)*cells).astype(int),0,cells-1)
    return float(len(set(zip(x.tolist(),y.tolist())))/(cells*cells))


def validate_matches(k1,k2,size_a,size_b,weights=None,threshold_px=1.5,min_matches=64,min_inlier_ratio=.55,min_coverage=.12):
    a=np.asarray(k1,float);b=np.asarray(k2,float)
    if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=2:raise ValueError('invalid match arrays')
    finite=np.isfinite(a).all(1)&np.isfinite(b).all(1)
    a=a[finite];b=b[finite];w=np.ones(len(a),float) if weights is None else np.asarray(weights,float)[finite]
    F,inlier=fit_fundamental(a,b,threshold_px)
    count=int(inlier.sum());ratio=count/max(1,len(a));cov=spatial_coverage(b,size_b,inlier)
    err=sampson_error(F,a,b) if F is not None else np.full(len(a),np.inf)
    med=float(np.median(err[inlier])) if count else None
    accepted=bool(F is not None and count>=min_matches and ratio>=min_inlier_ratio and cov>=min_coverage)
    return dict(accepted=accepted,match_count=len(a),inliers=count,inlier_ratio=float(ratio),candidate_coverage=float(cov),median_sampson_px=med,
                fundamental=F.tolist() if F is not None else None),a,b,w,inlier


def sparse_confidence_map(points,weights,inlier,size,out_max=256,radius=3):
    p=np.asarray(points,float);weights=np.asarray(weights,float);inlier=np.asarray(inlier,bool);w,h=size
    scale=min(1.,out_max/max(w,h));ow=max(1,round(w*scale));oh=max(1,round(h*scale));out=np.zeros((oh,ow),np.float32)
    ids=np.flatnonzero(inlier & np.isfinite(weights) & (weights>0))
    if len(ids):
        x=np.clip(np.rint(p[ids,0]*(ow-1)/max(w-1,1)).astype(int),0,ow-1);y=np.clip(np.rint(p[ids,1]*(oh-1)/max(h-1,1)).astype(int),0,oh-1)
        for xx,yy,v in zip(x,y,np.clip(weights[ids],0,1)):out[yy,xx]=max(out[yy,xx],float(v))
    # Conservative local support: only a small neighborhood around verified samples.
    for _ in range(max(0,int(radius))):
        n=out.copy();n[1:]=np.maximum(n[1:],out[:-1]);n[:-1]=np.maximum(n[:-1],out[1:]);n[:,1:]=np.maximum(n[:,1:],out[:,:-1]);n[:,:-1]=np.maximum(n[:,:-1],out[:,1:]);out=n
    return out

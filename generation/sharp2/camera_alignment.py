"""Validate externally estimated camera pairs with independent image correspondences.
Camera convention: OpenCV world-to-camera, intrinsics on upright native RGB.
No model inference, metric scale recovery or fusion is performed here.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from media_io import upright_rgb
from keyframe_analyzer import preview,features


def camera(data):
    k=np.asarray(data['K'],dtype=float); r=np.asarray(data['R'],dtype=float); t=np.asarray(data['t'],dtype=float)
    if k.shape!=(3,3) or r.shape!=(3,3) or t.shape!=(3,) or not all(np.isfinite(x).all() for x in (k,r,t)):
        raise ValueError('Invalid camera shape or values')
    if not np.allclose(r@r.T,np.eye(3),atol=1e-4) or not np.isclose(np.linalg.det(r),1,atol=1e-4): raise ValueError('Invalid rotation')
    if min(k[0,0],k[1,1])<=0 or not np.allclose(k[2],[0,0,1]) or abs(k[1,0])>1e-8: raise ValueError('Invalid intrinsics')
    return k,r,t


def validate_pair(a,b,pa,pb):
    import cv2
    ka,ra,ta=camera(a); kb,rb,tb=camera(b)
    pa=np.asarray(pa,float); pb=np.asarray(pb,float)
    if pa.shape!=pb.shape or pa.ndim!=2 or pa.shape[1]!=2 or not np.isfinite(pa).all() or not np.isfinite(pb).all(): raise ValueError('Invalid matches')
    if len(pa)<30: return dict(pose_verified=False,reason='insufficient_matches')
    ca=-ra.T@ta; cb=-rb.T@tb
    if np.linalg.norm(cb-ca)<1e-8: return dict(pose_verified=False,reason='zero_baseline')
    p1=ka@np.column_stack((ra,ta)); p2=kb@np.column_stack((rb,tb))
    h=cv2.triangulatePoints(p1,p2,pa.T,pb.T).T
    with np.errstate(divide='ignore',invalid='ignore'):
        x=h[:,:3]/h[:,3:]; xa=x@ra.T+ta; xb=x@rb.T+tb
        qa=xa@ka.T; qb=xb@kb.T
        err=np.maximum(np.linalg.norm(qa[:,:2]/qa[:,2:]-pa,axis=1),np.linalg.norm(qb[:,:2]/qb[:,2:]-pb,axis=1))
        u=x-ca; v=x-cb; cos=np.sum(u*v,axis=1)/(np.linalg.norm(u,axis=1)*np.linalg.norm(v,axis=1)); par=np.degrees(np.arccos(np.clip(cos,-1,1)))
    good=np.isfinite(err)&np.isfinite(par)&(xa[:,2]>0)&(xb[:,2]>0)&(err<=2)&(par>=1)
    ratio=float(good.mean()); count=int(good.sum())
    return dict(pose_verified=bool(count>=30 and ratio>=.85),inliers=count,match_count=len(pa),consistency=ratio,median_parallax_deg=float(np.median(par[good])) if count else None,median_error_px=float(np.median(err[good])) if count else None)


def match_images(a,b):
    import cv2
    def load(path):
        with Image.open(path) as im: rgb=upright_rgb(im)
        g=preview(rgb); k,d=features(g); return k,d,np.array([rgb.shape[1]/g.shape[1],rgb.shape[0]/g.shape[0]])
    ka,da,sa=load(a); kb,db,sb=load(b)
    if da is None or db is None or min(len(da),len(db))<2: return np.empty((0,2)),np.empty((0,2))
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING)
    def pairs(x,y): return {(p[0].queryIdx,p[0].trainIdx) for p in matcher.knnMatch(x,y,k=2) if len(p)==2 and p[0].distance<.75*p[1].distance}
    matches=sorted(pairs(da,db)&{(j,i) for i,j in pairs(db,da)})
    return np.array([ka[i].pt for i,j in matches]).reshape(-1,2)*sa,np.array([kb[j].pt for i,j in matches]).reshape(-1,2)*sb


def run(manifest,poses):
    anchor=manifest['anchor']; cameras=poses['cameras']; out=[]
    for c in manifest['candidates']:
        name=c['image']; row=dict(c,pose_verified=False)
        if anchor in cameras and name in cameras:
            pa,pb=match_images(anchor,name); report=validate_pair(cameras[anchor],cameras[name],pa,pb)
            row['alignment_report']=report
        else: row['alignment_report']={'pose_verified':False,'reason':'missing_camera'}
        # Pairwise reprojection alone cannot establish surface overlap or signed orbit angle.
        out.append(row)
    return dict(manifest,candidates=out,geometry_verified=False,alignment_backend=poses.get('backend','external'))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('manifest'); p.add_argument('poses'); p.add_argument('output'); a=p.parse_args()
    result=run(json.loads(Path(a.manifest).read_text(encoding='utf-8')),json.loads(Path(a.poses).read_text(encoding='utf-8')))
    with Path(a.output).open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)

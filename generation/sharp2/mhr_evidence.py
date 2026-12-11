"""Experimental SAM 3D Body boundary. MHR is a model hypothesis, not surface truth.
All geometry is camera XYZ, +Z forward; input K uses native half-pixel origin.
No automatic scale, fitting, assignment, transport, or geometry publication.
"""
import numpy as np
from camera_contract import intrinsics


def prediction(output,faces,K):
    k=intrinsics(K)
    def array(name,shape=None):
        x=np.asarray(output[name])
        if x.dtype.kind!='f' or not np.isfinite(x).all() or (shape is not None and x.shape!=shape):raise ValueError('invalid MHR '+name)
        return x.astype(np.float64)
    v=array('pred_vertices'); t=array('pred_cam_t',(3,)); j=array('pred_keypoints_3d'); uv=array('pred_keypoints_2d'); f=np.asarray(output['focal_length'])
    if f.size!=1 or not np.isclose(float(f.item()),k[0,0],rtol=1e-5,atol=1e-3):raise ValueError('MHR focal mismatch')
    if v.ndim!=2 or v.shape[1]!=3 or j.ndim!=2 or j.shape[1]!=3 or uv.shape!=(len(j),2) or len(j)<8:raise ValueError('invalid MHR point shapes')
    faces=np.asarray(faces)
    if faces.ndim!=2 or faces.shape[1]!=3 or faces.dtype.kind not in 'iu' or not len(faces) or faces.min()<0 or faces.max()>=len(v):raise ValueError('invalid MHR faces')
    vc=v+t;jc=j+t
    if np.any(vc[:,2]<=1e-5) or np.any(jc[:,2]<=1e-5):raise ValueError('MHR crosses camera near plane')
    reproj=jc@k.T;reproj=reproj[:,:2]/reproj[:,2:]
    err=np.linalg.norm(reproj-uv,axis=1)
    # Compare against the model's own 2D prediction: convention check only.
    if float(np.max(err))>.5:raise ValueError('MHR internal projection mismatch: '+str(float(np.max(err))))
    out=dict(vertices=vc.astype(np.float32),faces=faces.astype(np.int32),keypoints=jc.astype(np.float32),keypoints_2d_native=uv.astype(np.float32),K_native=k,image_projection_max_px=float(err.max()),camera_translation=t)
    for key in ('pred_joint_coords','pred_global_rots','shape_params','scale_params','body_pose_params','hand_pose_params','expr_params','mhr_model_params'):
        if key in output:out[key]=array(key).astype(np.float32) # preserve native convention, not a rig export
    return out


def raster_envelope(vertices,faces,K,hw,*,max_work=40_000_000):
    """Perspective-correct nearest/farthest triangle intersections at pixel centres.
    Farthest is NOT a solid occupancy test (multiple surfaces, open topology).
    Bounded CPU reference, no vertex splatting or external renderer required.
    """
    v=np.asarray(vertices,dtype=np.float64);f=np.asarray(faces);k=intrinsics(K)
    h,w=hw
    if type(h) is not int or type(w) is not int or min(h,w)<1 or h*w>1_100_000:raise ValueError('invalid envelope raster budget')
    if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all() or np.any(v[:,2]<=1e-5) or f.ndim!=2 or f.shape[1]!=3 or f.dtype.kind not in 'iu' or not len(f) or f.min()<0 or f.max()>=len(v):raise ValueError('invalid mesh')
    uv=(v@k.T)[:,:2]/v[:,2:];near=np.full((h,w),np.inf);far=np.full((h,w),-np.inf);work=0
    for ids in f:
        a,b,c=uv[ids];ab=b-a;ac=c-a;det=ab[0]*ac[1]-ab[1]*ac[0]
        if abs(det)<1e-10:continue
        lo=np.maximum(np.ceil(np.min((a,b,c),axis=0)),[0,0]);hi=np.minimum(np.floor(np.max((a,b,c),axis=0)),[w-1,h-1])
        if np.any(hi<lo):continue
        x0,y0=lo.astype(int);x1,y1=hi.astype(int)+1
        work+=(x1-x0)*(y1-y0)
        if work>max_work:raise ValueError('mesh raster work budget exceeded')
        yy,xx=np.ogrid[y0:y1,x0:x1];dx=xx-a[0];dy=yy-a[1]
        u=(dx*ac[1]-dy*ac[0])/det;vv=(ab[0]*dy-ab[1]*dx)/det;ww=1-u-vv
        inside=(u>=-1e-8)&(vv>=-1e-8)&(ww>=-1e-8)
        iz=ww/v[ids[0],2]+u/v[ids[1],2]+vv/v[ids[2],2];z=np.divide(1.,iz,out=np.zeros_like(iz),where=inside&(iz>0));inside&=iz>0
        n=near[y0:y1,x0:x1];r=far[y0:y1,x0:x1]
        np.minimum(n,z,out=n,where=inside);np.maximum(r,z,out=r,where=inside)
    valid=np.isfinite(near)&np.isfinite(far)
    return np.where(valid,near,np.nan).astype(np.float32),np.where(valid,far,np.nan).astype(np.float32)


def compare_visible(front,prior,mask):
    """Relative scale diagnostic only, never aligns or publishes the mesh."""
    a,b,m=map(np.asarray,(front,prior,mask))
    if a.shape!=b.shape or a.shape!=m.shape or m.dtype!=np.bool_:raise ValueError('unaligned evidence')
    valid=m&np.isfinite(a)&(a>0)&np.isfinite(b)&(b>0)
    n=int(valid.sum());report=dict(overlap=n,subject_pixels=int(m.sum()),geometry_published=False,metric_validated=False)
    if n<128:return dict(report,status='insufficient_overlap')
    d=np.log(b[valid].astype(float))-np.log(a[valid].astype(float));s=float(np.median(d));return dict(report,status='diagnostic_only',relative_scale=float(np.exp(s)),median_abs_log_residual=float(np.median(np.abs(d-s))),p95_abs_log_residual=float(np.quantile(np.abs(d-s),.95)),role='relative visible depth comparison; MHR skin differs from clothing/hair')

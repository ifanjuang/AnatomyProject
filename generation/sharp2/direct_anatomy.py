"""Diagnostic visible-surface 3DGS initialization; no SHARP mutation or inpainting."""
import numpy as np
from scipy.spatial.transform import Rotation
from camera_contract import intrinsics
from canonical_ply import write as write_ply
from ply_audit import audit, REQUIRED
from refine_direct import sh_from_rgb


def valid_depth(z, alpha):
    z,alpha=np.asarray(z),np.asarray(alpha)
    if z.ndim!=2 or alpha.shape!=z.shape or not np.isfinite(alpha).all() or np.any((alpha<0)|(alpha>1)):
        raise ValueError('invalid depth/alpha grid')
    return np.isfinite(z)&(z>0)&(alpha>.8)


def build(z,alpha,rgb,K,*,normals=None,support=None,stride=1,sigma=.65,thickness=.12,jump=.035,max_points=2_000_000):
    """One thin 3D Gaussian per admitted grid sample. Integer pixel K, sRGB DC.

    Use edge-aware one-sided or central depth differences, then a tangent-plane
    ray differential to set anisotropic scales. No texture-to-depth inference.
    Predicted normals only replace geometric normals when locally corroborated.
    """
    z=np.asarray(z,dtype=np.float32); alpha=np.asarray(alpha,dtype=np.float32); rgb=np.asarray(rgb)
    K=intrinsics(K); inv=np.linalg.inv(K)
    if rgb.shape!=(*z.shape,3) or rgb.dtype!=np.uint8:raise ValueError('expected aligned uint8 RGB')
    if type(stride)!=int or stride<1 or type(max_points)!=int or max_points<1 or not (.3<=sigma<=1.2 and .01<=thickness<=.3 and 0<jump<=.1):raise ValueError('invalid sampling settings')
    valid=valid_depth(z,alpha); mask=valid.copy()
    if support is not None:
        support=np.asarray(support)
        if support.shape!=z.shape or support.dtype!=bool:raise ValueError('invalid common support')
        mask &= support
    if normals is not None and np.shape(normals)!=(*z.shape,3):raise ValueError('normal grid mismatch')
    h,w=z.shape; ys,xs=np.nonzero(mask[::stride,::stride]);ys*=stride;xs*=stride
    if not len(xs) or len(xs)>max_points:raise ValueError('empty sample or Gaussian budget exceeded; choose explicit stride')
    result={k:[] for k in ('means','quats','scales','opacities','rgb','uv','normal')}; normal_used=0; clipped=0; rejected=0
    def points(x,y):
        uv=np.stack((x,y,np.ones(len(x))),axis=1);return (uv@inv.T)*z[y,x,None]
    for i in range(0,len(xs),65536):
        x,y=xs[i:i+65536],ys[i:i+65536]; p=points(x,y); zz=z[y,x]
        # Do not let a tangent borrow a point across an invalid region or depth step.
        def direction(dx,dy):
            v=[];ok=[]
            for s in (-1,1):
                xx=np.clip(x+s*dx,0,w-1); yy=np.clip(y+s*dy,0,h-1)
                d=z[yy,xx]; good=valid[yy,xx]&((xx!=x)|(yy!=y))&(np.abs(d-zz)<=jump*zz)
                v.append(np.where(good[:,None],s*(points(xx,yy)-p),0.));ok.append(good)
            count=ok[0].astype(int)+ok[1].astype(int)
            return (v[0]+v[1])/np.maximum(count,1)[:,None],count>0
        tx,vx=direction(1,0);ty,vy=direction(0,1)
        n=np.cross(tx,ty); norm=np.linalg.norm(n,axis=1);good=vx&vy&np.isfinite(norm)&(norm>0)
        n=np.divide(n,norm[:,None],out=np.zeros_like(n),where=good[:,None])
        ray=p/zz[:,None]; n=np.where((np.sum(n*ray,axis=1)<0)[:,None],-n,n)
        if normals is not None:
            ext=np.asarray(normals[y,x],dtype=float); l=np.linalg.norm(ext,axis=1); dot=np.sum(ext*n,axis=1)
            use=good&np.isfinite(l)&(np.abs(l-1)<.05)&(np.abs(dot)/np.maximum(l,1e-12)>=np.cos(np.deg2rad(25)))
            ext=ext/np.maximum(l,1e-12)[:,None];ext=np.where((dot<0)[:,None],-ext,ext)
            n=np.where(use[:,None],ext,n);normal_used+=int(use.sum())
        den=np.sum(ray*n,axis=1);good &= np.isfinite(den)&(den>.15*np.linalg.norm(ray,axis=1))
        rejected+=int((~good).sum())
        if not good.any():continue
        x,y,p,zz,n,ray,den=(a[good] for a in (x,y,p,zz,n,ray,den))
        # Differential of intersection between ray K^-1[u,v,1] and local tangent plane.
        D=zz[:,None,None]*(inv[None,:,:2]-ray[:,:,None]*(n@inv[:,:2])[:,None,:]/den[:,None,None])
        U,S,_=np.linalg.svd(D,full_matrices=False)
        # Limit the surface footprint at grazing angles. Never enlarge across rejected support.
        limit=3*zz[:,None]/min(K[0,0],K[1,1]);clipped+=int((S>limit).any(axis=1).sum())
        S=np.minimum(S,limit)*sigma*stride
        R=np.concatenate((U,np.cross(U[:,:,0],U[:,:,1])[:,:,None]),axis=2)
        q=Rotation.from_matrix(R).as_quat()[:,[3,0,1,2]]
        scale=np.column_stack((S,thickness*S[:,1])); opacity=.98*alpha[y,x]
        for k,a in zip(result,(p,q,scale,opacity,rgb[y,x],np.column_stack((x,y)),n)):result[k].append(a)
    if not result['means']:raise ValueError('no supported tangent samples')
    data={k:np.concatenate(v).astype(np.int32 if k=='uv' else np.uint8 if k=='rgb' else np.float32) for k,v in result.items()}
    # Audit coverage is an initialization statistic, not rendered alpha coverage.
    return data,dict(requested_samples=len(xs),gaussians=len(data['means']),rejected_tangent_samples=rejected,external_normals_corroborated_before_grazing_gate=normal_used,footprint_clamped=clipped,stride=stride,sigma_px=sigma,normal_thickness_ratio=thickness,depth_jump_relative=jump,valid_depth_pixels=int(valid.sum()),common_support_pixels=int(mask.sum()),metric_validated=False)


def export(path,d):
    """Standard scalar 3DGS PLY, sRGB SH degree 0, log scales/logit opacity/WXYZ."""
    o=d['opacities']; a=np.column_stack((d['means'],sh_from_rgb(d['rgb'].astype(np.float32)/255),np.log(o)-np.log1p(-o),np.log(d['scales']),d['quats']))
    v=np.empty(len(a),dtype=[(k,'<f4') for k in REQUIRED])
    for j,k in enumerate(REQUIRED):v[k]=a[:,j]
    write_ply(path,v)
    r=audit(path,mmap=False)
    if r['status']!='passed' or r['nonunit_quaternion'] or r['nonpositive_z']:raise ValueError('direct Gaussian PLY audit rejected')
    return r

"""Diagnostic visible ray/triangle correspondence against an already aligned mesh.
Never infers FLAME/MHR vertex equivalence or aligns cameras/identities. Face/point
region IDs must be supplied in the same externally qualified namespace.
"""
import numpy as np
from camera_contract import intrinsics


def register(points, point_region, point_allowed, vertices, faces, face_region, face_allowed, K,
             *, relative_depth_tol=.015, absolute_depth_tol=None, min_cos=.25, edge_margin=.015, max_pairs=20_000_000):
    """Exact ray intersections; nearest surface includes rejected/other regions.
    Reject near-ties (including seam/edge ambiguities), grazing rays and mismatch.
    Optional absolute depth cap uses the declared common coordinate units,
    not millimeters unless scale is independently qualified.
    Deliberately bounded O(P*F) oracle, not the production HD GPU backend.
    """
    x=np.asarray(points,dtype=float);v=np.asarray(vertices,dtype=float); f=np.asarray(faces)
    pr,pa,fr,fa=map(np.asarray,(point_region,point_allowed,face_region,face_allowed)); k=intrinsics(K)
    if (x.ndim!=2 or x.shape[1]!=3 or v.ndim!=2 or v.shape[1]!=3 or not len(v) or not np.isfinite(v).all() or (v[:,2]<=1e-5).any() or
        f.ndim!=2 or f.shape[1]!=3 or not len(f) or f.dtype.kind not in 'iu' or f.min()<0 or f.max()>=len(v) or
        pr.shape!=(len(x),) or pa.shape!=pr.shape or fr.shape!=(len(f),) or fa.shape!=fr.shape or
        pr.dtype.kind not in 'iu' or fr.dtype.kind not in 'iu' or pa.dtype!=bool or fa.dtype!=bool or
        not 0<relative_depth_tol<=.035 or not 0<min_cos<=1 or not 0<=edge_margin<1/3 or
        (absolute_depth_tol is not None and (not np.isfinite(absolute_depth_tol) or absolute_depth_tol<=0)) or
        type(max_pairs)!=int or max_pairs<1 or int(pa.sum())*len(f)>max_pairs):
        raise ValueError('invalid registration contract/budget')
    t=v[f]; a=t[:,0]; e=t[:,1]-a; g=t[:,2]-a; normal=np.cross(e,g); norm=np.linalg.norm(normal,axis=1)
    if np.any(norm<=1e-12):raise ValueError('degenerate mesh triangle')
    normal/=norm[:,None]
    result=dict(face=np.full(len(x),-1,np.int64),barycentric=np.full((len(x),3),np.nan),
                uv_pixel=np.full((len(x),2),np.nan),relative_depth_error=np.full(len(x),np.nan),
                absolute_depth_error=np.full(len(x),np.nan),
                accepted=np.zeros(len(x),bool),reason=np.full(len(x),1,np.uint8))
    for i in np.flatnonzero(pa):
        if not np.isfinite(x[i]).all() or x[i,2]<=1e-5 or pr[i]<0:
            result['reason'][i]=2;continue
        ray=x[i]/x[i,2]; h=np.cross(np.broadcast_to(ray,e.shape),g); det=np.einsum('ij,ij->i',e,h)
        good=np.abs(det)>1e-12; inv=np.divide(1.,det,out=np.zeros_like(det),where=good)
        s=-a; u=inv*np.einsum('ij,ij->i',s,h); q=np.cross(s,e)
        w=inv*(q@ray); z=inv*np.einsum('ij,ij->i',g,q)
        valid=good&(u>=-1e-9)&(w>=-1e-9)&(u+w<=1+1e-9)&(z>1e-5)
        js=np.flatnonzero(valid)
        if not len(js):result['reason'][i]=3;continue
        j=js[np.argmin(z[js])]; b=np.array([1-u[j]-w[j],u[j],w[j]])
        delta=abs(z[j]-x[i,2]);err=delta/x[i,2];result['relative_depth_error'][i]=err
        result['absolute_depth_error'][i]=delta
        # All triangles occlude, even an inadmissible or back-facing nearest face.
        if np.count_nonzero(np.abs(z[js]-z[j])<=1e-5*z[j])!=1 or b.min()<edge_margin:
            result['reason'][i]=4;continue
        if absolute_depth_tol is not None and delta>absolute_depth_tol:
            result['reason'][i]=6;continue
        if not fa[j] or fr[j]!=pr[i] or err>relative_depth_tol or -normal[j]@ray/np.linalg.norm(ray)<min_cos:
            result['reason'][i]=5;continue
        result['face'][i]=j;result['barycentric'][i]=b;result['uv_pixel'][i]=(k@ray)[:2]
        result['accepted'][i]=True;result['reason'][i]=0
    return result

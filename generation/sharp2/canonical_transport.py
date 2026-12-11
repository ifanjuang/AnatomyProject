"""CPU reference transport for explicitly admitted, same-topology triangle bindings.
No automatic anatomical correspondence. Thin-surface thickness is a declared model.
Unadmitted rows (including background) are copied unchanged. No opacity/SH edits.
"""
import numpy as np


def _basis(t):
    e=np.stack((t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=-1)
    cross=np.cross(e[:,:,0],e[:,:,1]); area=np.linalg.norm(cross,axis=1)
    n=np.divide(cross,area[:,None],out=np.zeros_like(cross),where=area[:,None]>0)
    scale=np.sqrt(area)
    return np.concatenate((e,(n*scale[:,None])[:,:,None]),axis=2),scale


def transport(rest_triangles, posed_triangles, face_id, barycentric, means, covariance,
              normals, admitted, *, thickness='constant', min_stretch=.25,max_stretch=4.,
              max_condition=100.,max_offset_fraction=.25, min_barycentric=0.,
              footprint_sigma=3.5, strict_footprint=False):
    """Transfer center offsets, full SPD covariance and covector normals.
    Arrays must share units/frame within each pose; face order and winding must
    already match. Face orientation alone cannot detect an inverted 3D triangle.
    A constant normal stretch or sqrt(area ratio) is explicit, not volume physics.
    The projected center must lie in its triangle. A finite k-sigma projected
    covariance support is measured in barycentric coordinates; crossing an edge
    is diagnostic by default (not all edges are semantic seams). Strict mode
    rejects it. This is not a bound on infinite Gaussian tails.
    Rejected rows are returned unchanged in the *rest* frame, so the caller MUST
    inspect accepted and never render these as a coherent posed asset.
    """
    r,p,b,m,c,n=map(lambda x:np.asarray(x,dtype=np.float64),(rest_triangles,posed_triangles,barycentric,means,covariance,normals))
    ids=np.asarray(face_id); ok=np.asarray(admitted)
    N=len(m)
    if (r.ndim!=3 or r.shape[1:]!=(3,3) or p.shape!=r.shape or not len(r) or
        m.shape!=(N,3) or c.shape!=(N,3,3) or n.shape!=(N,3) or b.shape!=(N,3) or
        ids.shape!=(N,) or ids.dtype.kind not in 'iu' or ok.shape!=(N,) or ok.dtype!=bool or
        not all(np.isfinite(a).all() for a in (r,p,m,c,n)) or
        thickness not in ('constant','area_sqrt') or not 0<min_stretch<=1<=max_stretch or
        not np.isfinite([min_stretch,max_stretch,max_condition,max_offset_fraction,min_barycentric,footprint_sigma]).all() or
        max_condition<1 or max_offset_fraction<0 or not 0<=min_barycentric<1/3 or
        footprint_sigma<=0 or type(strict_footprint)!=bool):
        raise ValueError('invalid transport contract')
    result=dict(means=m.copy(),covariance=c.copy(),normals=n.copy(),accepted=np.zeros(N,bool),
                reason=np.full(N,1,np.uint8),gradient=np.full((N,3,3),np.nan),
                center_barycentric=np.full((N,3),np.nan),
                footprint_margin=np.full((N,3),np.nan),footprint_inside=np.zeros(N,bool),
                barycentric_gradient=np.full((N,3,3),np.nan))
    basis_cache={}
    for i in np.flatnonzero(ok):
        j=int(ids[i]); q=b[i]
        if not 0<=j<len(r) or not np.isfinite(q).all() or np.any(q<min_barycentric) or not np.isclose(q.sum(),1,rtol=0,atol=1e-8):
            result['reason'][i]=2; continue
        if j not in basis_cache:
            A,sa=_basis(r[j:j+1]); B,sb=_basis(p[j:j+1]); A=A[0];B=B[0]; sa=sa[0];sb=sb[0]
            if min(sa,sb)<=1e-12 or max(np.linalg.cond(A),np.linalg.cond(B))>max_condition:
                basis_cache[j]=(3,None,None,None)
            else:
                if thickness=='constant':B[:,2]*=sa/sb
                F=np.linalg.solve(A.T,B.T).T
                s=np.linalg.svd(F,compute_uv=False)
                G=np.linalg.solve(A,np.eye(3))[:2]
                G=np.vstack((-G.sum(axis=0),G))
                basis_cache[j]=(4 if s[-1]<min_stretch or s[0]>max_stretch else 0,F,sa,G)
        reason,F,sa,G=basis_cache[j]
        if reason:
            result['reason'][i]=reason;continue
        anchor=q@r[j]; offset=m[i]-anchor
        if np.linalg.norm(offset)>max_offset_fraction*sa:
            result['reason'][i]=5;continue
        if not np.allclose(c[i],c[i].T,rtol=1e-8,atol=1e-12) or np.linalg.eigvalsh(c[i])[0]<=0 or np.linalg.norm(n[i])<1e-12:
            result['reason'][i]=6;continue
        # Orthogonal projection onto the source face in barycentric coordinates.
        # q is the ray anchor, not necessarily the actual Gaussian center.
        center=q+G@offset
        if np.any(center < min_barycentric-1e-10):
            result['reason'][i]=7;continue
        sigma=np.sqrt(np.maximum(0.,np.einsum('ij,jk,ik->i',G,c[i],G)))
        margin=center-footprint_sigma*sigma-min_barycentric
        inside=bool(np.all(margin>=-1e-10))
        result['center_barycentric'][i]=center
        result['footprint_margin'][i]=margin
        result['footprint_inside'][i]=inside
        result['barycentric_gradient'][i]=G
        if strict_footprint and not inside:
            result['reason'][i]=8;continue
        nn=np.linalg.solve(F.T,n[i]); cc=F@c[i]@F.T
        mm=q@p[j]+F@offset
        if not np.isfinite(mm).all() or not np.isfinite(cc).all() or not np.isfinite(nn).all() or np.linalg.eigvalsh((cc+cc.T)/2)[0]<=0 or np.linalg.norm(nn)<1e-12:
            result['reason'][i]=6;continue
        result['means'][i]=mm;result['covariance'][i]=(cc+cc.T)/2;result['normals'][i]=nn/np.linalg.norm(nn)
        result['gradient'][i]=F;result['accepted'][i]=True;result['reason'][i]=0
    return result


def inherit_children(parent_face, parent_region, child_face, child_region, child_admitted):
    """Only a separately admitted child on the same triangle/region inherits.
    Different face or region requires a new qualified binding, never nearest guess.
    """
    a,b,c,d,e=map(np.asarray,(parent_face,parent_region,child_face,child_region,child_admitted))
    if a.ndim!=1 or any(x.shape!=a.shape for x in (b,c,d,e)) or any(x.dtype.kind not in 'iu' for x in (a,b,c,d)) or e.dtype!=bool:
        raise ValueError('invalid inheritance arrays')
    return e&(a>=0)&(b>=0)&(a==c)&(b==d)

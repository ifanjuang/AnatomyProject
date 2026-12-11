"""Conservative multiface support oracle for 9E (CPU, diagnostic only).

Walk *all* connected edges hit by the projected finite Gaussian ellipsoid, not
just a center or a sparse set of rays. A single affine transport is admitted
only when the neighboring local maps agree within declared error budgets.
Optional bounded near-planar charts use an explicit tangent projection;
strongly curved patches and seams are deliberately not unfolded or blended.
"""
from collections import defaultdict, deque
import numpy as np
from canonical_transport import _basis

# Stable numeric reason contract for NPZ; 0 admitted, 1 not evaluated.
REASONS = {0:'compatible',1:'not_evaluated',2:'open_boundary',3:'nonmanifold_or_winding',
           4:'semantic_boundary',5:'uv_seam',6:'curved_or_degenerate_source',
           7:'invalid_target_gradient',8:'warp_disagreement',9:'uv_disagreement',
           10:'patch_budget',11:'ill_conditioned_footprint',12:'center_outside_anchor',13:'projected_chart_overlap'}


def _segment_distance2(a,b):
    """Squared distance origin to a segment, in whitened tangent coordinates."""
    d=b-a; dd=float(d@d)
    t=np.clip(-float(a@d)/dd,0.,1.) if dd>0 else 0.
    q=a+t*d
    return float(q@q)


def _interior_overlap(a,b):
    """Separating axes of two convex projected triangles (closed edges allowed).
    Numerical tolerance is in whitened, sigma-normalized chart coordinates.
    Only visited triangles are compared, not the global mesh.
    """
    for tri in (a,b):
        for d in np.roll(tri,-1,axis=0)-tri:
            length=np.linalg.norm(d)
            if length<=1e-14:return True
            axis=np.array([-d[1],d[0]])/length
            x=a@axis;y=b@axis
            scale=max(1.,np.max(np.abs(x)),np.max(np.abs(y)))
            if min(x.max(),y.max())-max(x.min(),y.min())<=1e-12*scale:return False
    return True


class PatchOracle:
    def __init__(self, source, target, faces, corner_uv, regions, allowed, *,
                 thickness='constant', max_faces=64, plane_tol=1e-8,
                 seam_tol=1e-9, uv_error_tol=1e-6, warp_sigma_tol=.05,
                 gradient_tol=.05, min_stretch=.25, max_stretch=4., max_condition=100.,
                 curved=False,max_normal_angle_deg=5.,plane_sigma_tol=.25):
        self.v=np.asarray(source,dtype=np.float64); self.p=np.asarray(target,dtype=np.float64)
        self.f=np.asarray(faces); self.uv=np.asarray(corner_uv,dtype=np.float64)
        self.reg=np.asarray(regions); self.allow=np.asarray(allowed)
        V=len(self.v); M=len(self.f)
        scalars=[plane_tol,seam_tol,uv_error_tol,warp_sigma_tol,gradient_tol,min_stretch,max_stretch,max_condition,max_normal_angle_deg,plane_sigma_tol]
        if (self.v.shape!=(V,3) or self.p.shape!=self.v.shape or self.f.shape!=(M,3) or not M or
            self.f.dtype.kind not in 'iu' or np.any(self.f<0) or np.any(self.f>=V) or
            self.uv.shape!=(M,3,2) or self.reg.shape!=(M,) or self.reg.dtype.kind not in 'iu' or
            self.allow.shape!=(M,) or self.allow.dtype!=bool or not all(np.isfinite(a).all() for a in (self.v,self.p,self.uv)) or
            any(len(set(map(int,t)))!=3 for t in self.f) or
            thickness not in ('constant','area_sqrt') or not isinstance(max_faces,int) or isinstance(max_faces,bool) or not 1<=max_faces<=256 or
            not np.isfinite(scalars).all() or min(scalars[:5])<0 or not 0<min_stretch<=1<=max_stretch or max_condition<1 or
            type(curved)!=bool or not 0<max_normal_angle_deg<=30 or plane_sigma_tol<0):
            raise ValueError('invalid multiface contract')
        self.thickness=thickness;self.max_faces=max_faces;self.plane_tol=plane_tol;self.seam_tol=seam_tol
        self.uv_error_tol=uv_error_tol;self.warp_sigma_tol=warp_sigma_tol;self.gradient_tol=gradient_tol
        self.min_stretch=min_stretch;self.max_stretch=max_stretch;self.max_condition=max_condition
        self.curved=curved;self.max_normal_angle_deg=max_normal_angle_deg;self.plane_sigma_tol=plane_sigma_tol
        self.edges=defaultdict(list);self.maps={}
        for j,t in enumerate(self.f):
            for k in range(3):
                a,b=int(t[k]),int(t[(k+1)%3]);self.edges[tuple(sorted((a,b)))].append((j,k,a,b))

    def _map(self,j):
        if j in self.maps:return self.maps[j]
        s=self.v[self.f[j]];p=self.p[self.f[j]]
        A,sa=_basis(s[None]);B,sb=_basis(p[None]);A=A[0];B=B[0];sa=sa[0];sb=sb[0]
        if sa<=1e-12 or not np.isfinite(A).all() or np.linalg.cond(A)>self.max_condition:
            out=(6,None)
        elif sb<=1e-12 or not np.isfinite(B).all() or np.linalg.cond(B)>self.max_condition:
            out=(7,None)
        else:
            if self.thickness=='constant':B[:,2]*=sa/sb
            F=np.linalg.solve(A.T,B.T).T; stretch=np.linalg.svd(F,compute_uv=False)
            if stretch[-1]<self.min_stretch or stretch[0]>self.max_stretch:
                out=(7,None)
            else:
                G=np.linalg.solve(A,np.eye(3))[:2];J=(self.uv[j,1:]-self.uv[j,0]).T@G
                # Reject degenerate UV charts, even when the shared edge agrees.
                if np.linalg.matrix_rank(J)<2:out=(9,None)
                else:out=(0,(F,J,s[0],p[0],self.uv[j,0],A[:,2]/sa,sa))
        self.maps[j]=out;return out

    def check(self,face,mean,covariance,sigma=3.5):
        """Return reason, visited count, warp bound, UV bound, relative gradient gap.

        Bounds are conservative triangle-affine disagreement over the entire
        finite 3D ellipsoid, not a reconstruction-accuracy estimate. Edge
        reachability uses exact tangent ellipse/segment intersection (up to
        float64 tolerance). No guarantee for nonadjacent self-intersections.
        """
        m=np.asarray(mean,dtype=np.float64);C=np.asarray(covariance,dtype=np.float64);j=int(face)
        if (not 0<=j<len(self.f) or m.shape!=(3,) or C.shape!=(3,3) or not np.isfinite(m).all() or
            not np.isfinite(C).all() or not np.allclose(C,C.T,rtol=1e-8,atol=1e-12) or
            not np.isfinite(sigma) or sigma<=0):raise ValueError('invalid footprint')
        if not self.allow[j] or self.reg[j]<0:return (4,0,0.,0.,0.)
        reason,base=self._map(j)
        if reason:return (reason,0,0.,0.,0.)
        Fa,Ja,sa,pa,ua,na,scale=base
        try:
            A,_=_basis(self.v[self.f[j]][None]);bc=np.linalg.solve(A[0],m-sa)[:2]
            if np.min(np.r_[1-bc.sum(),bc]) < -1e-10:return (12,0,0.,0.,0.)
            L=np.linalg.cholesky((C+C.T)*.5)
            e=self.v[self.f[j,1]]-sa;e=e/np.linalg.norm(e)
            T=np.stack((e,np.cross(na,e)))
            H=T@L; E=H@H.T; W=np.linalg.cholesky(E)
            if np.linalg.cond(W)>1e8:return (11,0,0.,0.,0.)
            target_min_sigma=np.linalg.svd(Fa@L,compute_uv=False)[-1]
            if not np.isfinite(target_min_sigma) or target_min_sigma<=0:return (11,0,0.,0.,0.)
        except np.linalg.LinAlgError:return (11,0,0.,0.,0.)
        # Evaluate affine maps in local coordinates; avoid cancellation from large origins.
        center_target=pa+Fa@(m-sa);center_uv=ua+Ja@(m-sa); invFa=np.linalg.inv(Fa)
        if not np.isfinite(center_target).all() or not np.isfinite(center_uv).all():return (11,0,0.,0.,0.)
        plane_budget=self.plane_tol*scale
        cos_limit=1-1e-10
        if self.curved:
            plane_budget+=self.plane_sigma_tol*np.linalg.norm(na@L)
            cos_limit=np.cos(np.deg2rad(self.max_normal_angle_deg))
        seen={j};queue=deque([j]);warp=uvgap=grad=0.;projected=[]
        def done(code):return (code,len(seen),warp,uvgap,grad)
        while queue:
            k=queue.popleft();reason,data=self._map(k)
            if reason:return done(reason)
            F,J,s,p,u,n,_=data
            # Bound height and normal change in the source tangent chart. A
            # curved patch is admitted only by the explicit opt-in policy.
            if float(n@na)<cos_limit or np.max(np.abs((self.v[self.f[k]]-sa)@na))>plane_budget:
                return done(6)
            if self.curved:
                # UV for the shared projected chart: use actual face corners,
                # not an independent closest-point projection per face.
                edges=T@(self.v[self.f[k,1:]]-s).T
                if not np.isfinite(edges).all() or np.linalg.cond(edges)>self.max_condition:return done(6)
                J=np.linalg.solve(edges.T,(self.uv[k,1:]-u)).T@T
            dF=F-Fa;dJ=J-Ja
            grad_i=float(np.linalg.norm(dF@invFa,2))
            warp_i=float(np.linalg.norm(p+F@(m-s)-center_target)+sigma*np.linalg.norm(dF@L,2))
            uv_i=float(np.linalg.norm(u+J@(m-s)-center_uv)+sigma*np.linalg.norm(dJ@L,2))
            if not np.isfinite([grad_i,warp_i,uv_i]).all():return done(11)
            grad=max(grad,grad_i);warp=max(warp,warp_i);uvgap=max(uvgap,uv_i)
            if grad>self.gradient_tol or warp>self.warp_sigma_tol*target_min_sigma:return done(8)
            if uvgap>self.uv_error_tol:return done(9)
            tri=self.f[k];xy=np.linalg.solve(W,T@(self.v[tri]-m).T).T/sigma
            if not np.isfinite(xy).all():return done(11)
            if any(_interior_overlap(xy,other) for other in projected):return done(13)
            projected.append(xy)
            for i in range(3):
                # Conservative closed support: tangent contact also needs qualification.
                if _segment_distance2(xy[i],xy[(i+1)%3])>1+1e-10:continue
                a,b=int(tri[i]),int(tri[(i+1)%3]);entries=self.edges[tuple(sorted((a,b)))]
                if len(entries)==1:return done(2)
                if len(entries)!=2:return done(3)
                other=entries[1] if entries[0][0]==k else entries[0]
                h,l,aa,bb=other
                if h==k or (aa,bb)!=(b,a):return done(3)
                if not self.allow[h] or self.reg[h]!=self.reg[j]:return done(4)
                if (np.max(np.abs(self.uv[k,i]-self.uv[h,(l+1)%3]))>self.seam_tol or
                    np.max(np.abs(self.uv[k,(i+1)%3]-self.uv[h,l]))>self.seam_tol):return done(5)
                if h not in seen:
                    if len(seen)>=self.max_faces:return done(10)
                    seen.add(h);queue.append(h)
        return done(0)


def audit(source,target,faces,corner_uv,regions,allowed,face_id,means,covariance,admitted,*,sigma=3.5,**kwargs):
    oracle=PatchOracle(source,target,faces,corner_uv,regions,allowed,**kwargs)
    ids=np.asarray(face_id);m=np.asarray(means);c=np.asarray(covariance);ok=np.asarray(admitted);N=len(ids)
    if ids.shape!=(N,) or ids.dtype.kind not in 'iu' or m.shape!=(N,3) or c.shape!=(N,3,3) or ok.shape!=(N,) or ok.dtype!=bool:
        raise ValueError('invalid multiface rows')
    out=dict(patch_reason=np.ones(N,np.uint8),patch_faces=np.zeros(N,np.int32),
             patch_warp_bound=np.full(N,np.nan),patch_uv_bound=np.full(N,np.nan),patch_gradient_gap=np.full(N,np.nan))
    for i in np.flatnonzero(ok):
        values=oracle.check(ids[i],m[i],c[i],sigma)
        for key,value in zip(out,values):out[key][i]=value
    return out

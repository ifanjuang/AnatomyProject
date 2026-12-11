"""Device-native reference-equivalent cubature transport; no autograd required.

The raster taper is built by GuardedRay (SciPy EDT on CPU) and uploaded once.
Batched linear algebra stays on the tensor device. FP64 is deliberate until
FP32 error bounds and actual CUDA profiling are available.
"""
import itertools
import math
import torch
from adaptive_confidence import _rotation


class TorchGuardedRay:
    def __init__(self, warp, device, dtype=torch.float64):
        if dtype not in (torch.float32, torch.float64):
            raise ValueError('geometry requires FP32 or FP64')
        self.dtype=dtype
        self.r, self.t, self.valid, self.confidence = [
            torch.as_tensor(x, device=device) for x in
            (warp.r, warp.t, warp.valid, warp.confidence)]
        self.k=torch.as_tensor(warp.k,device=device,dtype=dtype)
        self.cap, self.sigma = warp.cap, warp.sigma

    def differential(self, p, strength=.5):
        if p.ndim != 2 or p.shape[1] != 3 or p.device != self.r.device or p.dtype != self.dtype or not 0 <= strength <= 1:
            raise ValueError('invalid tensor warp contract')
        h,w=self.r.shape
        valid=torch.isfinite(p).all(1)&(p[:,2]>0)
        z=torch.where(valid,p[:,2],1.)
        uv=torch.where(valid[:,None],p[:,:2],0.)/z[:,None]@self.k[:2,:2].T+self.k[:2,2]
        inside=valid&torch.isfinite(uv).all(1)&(uv[:,0]>=0)&(uv[:,0]<w-1)&(uv[:,1]>=0)&(uv[:,1]<h-1)
        uv=torch.where(inside[:,None],uv,0.)
        ij=uv.floor().long(); i,j=ij.unbind(1); u,v=(uv-ij).unbind(1)
        def sample(a):
            A,B,C,D=[x.to(p.dtype) for x in (a[j,i],a[j,i+1],a[j+1,i],a[j+1,i+1])]
            return A*(1-u)*(1-v)+B*u*(1-v)+C*(1-u)*v+D*u*v, torch.stack(((B-A)*(1-v)+(D-C)*v,(C-A)*(1-u)+(D-B)*u),1)
        support,ds=sample(self.valid)
        active=inside&(support>.999)
        den=torch.where(active,support,1.)
        def norm(a):
            val,d=sample(a);val=torch.where(active,val/den,1.)
            return val,torch.where(active[:,None],(d-val[:,None]*ds)/den[:,None],0.)
        a,da=norm(self.r); b,db=norm(self.t); c,dc=sample(self.confidence)
        c=torch.where(active,c,0.);dc=torch.where(active[:,None],dc,0.)
        raw=(b/a).log(); delta=raw.clamp(-self.cap,self.cap)
        dd=(db/b[:,None]-da/a[:,None])*(raw.abs()<self.cap)[:,None]
        off=(z/a).log(); weight=torch.exp(-.5*(off/self.sigma).square())
        phi=strength*c*delta*weight
        duv=strength*weight[:,None]*(dc*delta[:,None]+c[:,None]*dd+(c*delta*off/self.sigma**2)[:,None]*da/a[:,None])
        xy=duv@self.k[:2,:2]/z[:,None]
        safe_xy=torch.where(active[:,None],p[:,:2],0.)
        dz=-(xy*safe_xy).sum(1)/z-strength*c*delta*weight*off/(self.sigma**2*z)
        grad=torch.cat((xy,dz[:,None]),1)
        knot=(u<1e-8)|(v<1e-8)
        smooth=~(active&((knot&(duv.norm(dim=1)>1e-10))|((raw.abs()-self.cap).abs()<=1e-8)|(support<1-1e-8)))
        return torch.where(active,phi.exp(),1.),torch.where(active[:,None],grad,0.),smooth


def _quaternion(R):
    """WXYZ from the largest column of 4 q q^T; handles pi rotations."""
    a,b,c=R[:,0,0],R[:,1,1],R[:,2,2]
    wx=R[:,2,1]-R[:,1,2]; wy=R[:,0,2]-R[:,2,0]; wz=R[:,1,0]-R[:,0,1]
    xy=R[:,0,1]+R[:,1,0]; xz=R[:,0,2]+R[:,2,0]; yz=R[:,1,2]+R[:,2,1]
    M=torch.stack((1+a+b+c,wx,wy,wz,wx,1+a-b-c,xy,xz,wy,xy,1-a+b-c,yz,wz,xz,yz,1-a-b+c),1).reshape(-1,4,4)
    i=M.diagonal(dim1=1,dim2=2).argmax(1)
    q=M[torch.arange(len(R),device=R.device),:,i]
    return q/q.norm(dim=1,keepdim=True)


@torch.no_grad()
def transport(warp, xyz, scales, quaternions, *, strength=.5, chunk=4096,
              max_condition=3., affine_tol=.035, nonlinear_tol=.25, moment_tol=.10):
    p,s,q=xyz,scales,quaternions
    if p.ndim!=2 or p.shape[1]!=3 or s.shape!=p.shape or q.shape!=(len(p),4):
        raise ValueError('invalid Gaussian shapes')
    if any(v.device!=p.device or v.dtype!=p.dtype for v in (s,q)) or p.dtype not in (torch.float32,torch.float64):
        raise ValueError('invalid Gaussian tensor contract')
    if (type(chunk) is not int or chunk<1 or not all(math.isfinite(v) for v in (strength,max_condition,affine_tol,nonlinear_tol,moment_tol)) or not 0<=strength<=1 or max_condition<1 or not 0<affine_tol<nonlinear_tol or moment_tol<=0):
        raise ValueError('invalid transport settings')
    dtype=warp.dtype; device=p.device
    if warp.r.device!=device:raise ValueError('warp and Gaussian devices differ')
    out,sizes,rotations=p.clone(),s.clone(),q.clone()
    status=torch.zeros(len(p),dtype=torch.uint8,device=device)
    error_all=torch.full((len(p),),float('nan'),dtype=dtype,device=device); discrepancy=error_all.clone()
    eye=torch.eye(3,device=device,dtype=dtype)
    nodes=torch.cat((eye*math.sqrt(3),-eye*math.sqrt(3),torch.tensor(list(itertools.product((-1.,1.),repeat=3)),device=device,dtype=dtype)))
    for start in range(0,len(p),chunk):
        stop=min(start+chunk,len(p)); x,a,b=[v[start:stop].to(dtype) for v in (p,s,q)]
        ok=torch.isfinite(x).all(1)&(x[:,2]>0)&torch.isfinite(a).all(1)&(a>0).all(1)&torch.isfinite(b).all(1)&((b.norm(dim=1)-1).abs()<=1e-4)
        status[start:stop][~ok]=4
        ids=torch.where(ok)[0]+start
        if not len(ids):continue
        x,a,b=x[ok],a[ok],b[ok]
        root=_rotation(b/b.norm(dim=1,keepdim=True))*a[:,None,:]
        offsets=torch.einsum('nij,kj->nki',root,nodes)
        samples=x[:,None,:]+offsets
        f,grad,smooth=warp.differential(x,strength)
        j=f[:,None,None]*(eye+x[:,:,None]*grad[:,None,:])
        sv=torch.linalg.svdvals(j)
        good=(torch.linalg.det(j)>0)&(sv[:,0]<=max_condition*f)&(sv[:,-1]>=f/max_condition)&torch.isfinite(samples).all((1,2))&(samples[...,2]>0).all(1)
        status[ids]=3
        if not bool(good.any()):continue
        ids,x,root,samples,offsets,f,j,smooth=[v[good] for v in (ids,x,root,samples,offsets,f,j,smooth)]
        sf=warp.differential(samples.reshape(-1,3),strength)[0].reshape(len(ids),len(nodes))
        displacement=samples*(sf-1)[...,None]; cd=x*(f-1)[:,None]
        lr=j@root
        residual=displacement-cd[:,None,:]-torch.einsum('nij,nkj->nki',j-eye,offsets)
        mapped=offsets+displacement-cd[:,None,:]
        ax,co=mapped[:,:6],mapped[:,6:]; ma,mc=ax.mean(1),co.mean(1)
        ar=(ax-ma[:,None,:]).transpose(1,2)/math.sqrt(6); cr=(co-mc[:,None,:]).transpose(1,2)/math.sqrt(8)
        # One solve per batch, not four separate factorizations. A singular
        # primitive stays unchanged and cannot poison the remaining batch.
        rhs=torch.cat((residual.transpose(1,2),ar,cr,(ma-mc)[...,None]),dim=2)
        w,info=torch.linalg.solve_ex(lr,rhs,check_errors=False)
        good=(info==0)&torch.isfinite(w).all((1,2))
        if not bool(good.any()):continue
        ids,x,f,j,smooth,sf,lr,ar,ma,w=[v[good] for v in (ids,x,f,j,smooth,sf,lr,ar,ma,w)]
        e=w[:,:,:14].norm(dim=1).amax(1); error_all[ids]=e
        ident=(f==1)&(sf==1).all(1)&(j==eye).all((1,2));status[ids[ident]]=0
        affine=(e<=affine_tol)&smooth&~ident
        aw,cw,dm=w[:,:,14:20],w[:,:,20:28],w[:,:,28]
        dc=aw@aw.transpose(1,2)-cw@cw.transpose(1,2)
        agreement=torch.maximum(dm.norm(dim=1),dc.norm(dim=(1,2))/math.sqrt(3)); discrepancy[ids]=agreement
        sigma=~affine&~ident&(e<=nonlinear_tol)&(agreement<=moment_tol)
        ss=torch.linalg.svdvals(aw);sigma&=(ss[:,-1]>=1/max_condition)&(ss[:,0]<=max_condition)
        for mask,roots,centers,code in ((affine,lr,x*f[:,None],1),(sigma,ar,x*f[:,None]+ma,2)):
            if not bool(mask.any()):continue
            u,v,_=torch.linalg.svd(roots[mask],full_matrices=False)
            u[:,:,2]*=torch.where(torch.linalg.det(u)<0,-1.,1.)[:,None]
            dest=ids[mask]; quat=_quaternion(u)
            quat*=torch.where((quat*q[dest]).sum(1)<0,-1.,1.)[:,None]
            pp,vs,qs=centers[mask].to(p.dtype),v.to(p.dtype),quat.to(p.dtype)
            valid=torch.isfinite(pp).all(1)&(pp[:,2]>0)&torch.isfinite(vs).all(1)&(vs>0).all(1)&torch.isfinite(qs).all(1)
            dest=dest[valid];out[dest]=pp[valid];sizes[dest]=vs[valid];rotations[dest]=qs[valid];status[dest]=code
    return out,sizes,rotations,dict(status=status,nonlinearity=error_all,moment_disagreement=discrepancy)

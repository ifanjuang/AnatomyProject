"""Native-grid sampler: integer pixel centres, axial Z, explicit affine map.

All sampling tensors stay on the input device. No border replication, no
interpolation through missing depth or a depth discontinuity. A rejection is
unknown, not zero depth. Inverse-Z interpolation reproduces perspective planes.
"""
import math
import torch


class GeometrySampler:
    def __init__(self, depth, reference_to_native, *, alpha=None, normals=None, jump=.08, normal_angle=45.):
        if depth.ndim!=2 or min(depth.shape)<1 or depth.dtype not in (torch.float32,torch.float64):
            raise ValueError('invalid native depth')
        self.depth=depth; self.h,self.w=depth.shape
        self.transform=torch.as_tensor(reference_to_native,device=depth.device,dtype=depth.dtype)
        if self.transform.shape!=(2,3) or not bool(torch.isfinite(self.transform).all()) or abs(float(torch.linalg.det(self.transform[:,:2])))<1e-10:
            raise ValueError('invalid reference-to-native affine')
        if not math.isfinite(jump) or not 0<jump<=.25 or not math.isfinite(normal_angle) or not 0<normal_angle<90:
            raise ValueError('invalid sampling thresholds')
        self.jump=jump;self.cos=math.cos(math.radians(normal_angle))
        self.valid=torch.isfinite(depth)&(depth>0)&torch.isfinite(depth.reciprocal())
        self.alpha=alpha;self.normals=normals
        if alpha is not None:
            self._check(alpha,depth.shape)
            if not bool((torch.isfinite(alpha)&(alpha>=0)&(alpha<=1)).all()):raise ValueError('invalid alpha')
            self.valid=self.valid&(alpha>.8)
        if normals is not None:self._check(normals,(*depth.shape,3))

    def _check(self,x,shape):
        if x.shape!=shape or x.device!=self.depth.device or x.dtype!=self.depth.dtype:raise ValueError('native channels must share grid, device and dtype')

    @torch.no_grad()
    def sample(self, uv):
        if uv.ndim!=2 or uv.shape[1]!=2:raise ValueError('expected N x 2 reference pixels')
        self._check(uv,uv.shape)
        p=uv@self.transform[:,:2].T+self.transform[:,2]
        inside=torch.isfinite(p).all(1)&(p>=0).all(1)&(p<=p.new_tensor([self.w-1,self.h-1])).all(1)
        p=torch.where(inside[:,None],p,0.)
        x,y=p.unbind(1); ix=x.floor().long(); iy=y.floor().long(); dx=x-ix;dy=y-iy
        jx=(ix+1).clamp_max(self.w-1);jy=(iy+1).clamp_max(self.h-1)
        xx=torch.stack((ix,jx,ix,jx),1);yy=torch.stack((iy,iy,jy,jy),1)
        weights=torch.stack(((1-dx)*(1-dy),dx*(1-dy),(1-dx)*dy,dx*dy),1)
        active=weights>0
        z=self.depth[yy,xx]; valid=self.valid[yy,xx]
        supported=inside&((~active)|valid).all(1)
        safe=torch.where(valid,z,1.)
        log=safe.log();lo=torch.where(active,log,float('inf')).amin(1);hi=torch.where(active,log,-float('inf')).amax(1)
        span=hi-lo; good=supported&(span<=self.jump)
        inv=(weights/safe).sum(1); value=inv.reciprocal();good=good&torch.isfinite(value)&(value>0)
        out=dict(depth=torch.where(good,value,float('nan')),valid=good,
                 supported=supported,log_span=torch.where(supported,span,float('nan')))
        if self.alpha is not None:out['alpha']=torch.where(good,(weights*self.alpha[yy,xx]).sum(1),0.)
        if self.normals is not None:
            n=self.normals[yy,xx]; length=n.norm(dim=-1)
            ok=torch.isfinite(n).all(-1)&torch.isfinite(length)&(length>1e-8)
            n=torch.where(ok[...,None],n/length.clamp_min(1e-8)[...,None],0.)
            # Pairwise directed angular agreement: do not average opposing normals.
            dot=n@n.transpose(1,2); pairs=active[:,:,None]&active[:,None,:]
            agree=((~pairs)|(dot>=self.cos)).all((1,2))
            v=(n*weights[...,None]).sum(1);l=v.norm(dim=1)
            nok=good&((~active)|ok).all(1)&agree&(l>1e-8)
            out['normals']=torch.where(nok[:,None],v/l.clamp_min(1e-8)[:,None],float('nan'));out['normal_valid']=nok
        return out

    @torch.no_grad()
    def sample_xyz(self,xyz,reference_K):
        """Query camera-frame points without materializing another raster."""
        if xyz.ndim!=2 or xyz.shape[1]!=3:raise ValueError('expected N x 3 points')
        self._check(xyz,xyz.shape)
        K=torch.as_tensor(reference_K,dtype=xyz.dtype,device=xyz.device)
        if K.shape!=(3,3) or not bool(torch.isfinite(K).all()&(K.diag()[:2]>0).all()&(K[2]==K.new_tensor([0,0,1])).all()&(K[1,0]==0)):raise ValueError('invalid camera')
        ok=torch.isfinite(xyz).all(1)&(xyz[:,2]>0)
        z=torch.where(ok,xyz[:,2],1.)
        uv=xyz[:,:2]@K[:2,:2].T/z[:,None]+K[:2,2]
        return self.sample(torch.where(ok[:,None],uv,float('nan')))

    @torch.no_grad()
    def raster(self,shape,*,batch=65536):
        """Explicit materialization boundary for legacy dense consumers."""
        h,w=shape
        if min(h,w)<1 or type(batch) is not int or not 1<=batch<=262144:raise ValueError('invalid raster size/batch')
        result={}
        for start in range(0,h*w,batch):
            stop=min(h*w,start+batch); i=torch.arange(start,stop,device=self.depth.device)
            uv=torch.stack((i%w,i//w),1).to(self.depth.dtype)
            q=self.sample(uv)
            for k,v in q.items():
                if k not in result:result[k]=torch.empty((h*w,*v.shape[1:]),dtype=v.dtype,device=v.device)
                result[k][start:stop]=v
        return {k:v.reshape(h,w,*v.shape[1:]) for k,v in result.items()}

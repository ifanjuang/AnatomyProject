"""Small differentiable reference raster, not a gsplat replacement.
Classic pinhole Jacobian, EWA covariance + 0.3 pixel variance, depth-sorted
front-to-back alpha composition. Deliberately bounded; no tile acceleration.
"""
import torch
from adaptive_confidence import _rotation

class ReferenceRaster:
    version='sharp2-reference-ewa-v1'
    def __call__(self,p,q,s,o,c,view,K,w,h,**opts):
        if len(p)*w*h>2_000_000 or len(p)==0 or view.shape!=(1,4,4) or K.shape!=(1,3,3) or not torch.allclose(view[0],torch.eye(4,device=p.device,dtype=p.dtype)):
            raise ValueError('reference raster is limited to small identity-view scenes')
        if opts.get('rasterize_mode','classic')!='classic' or opts.get('render_mode','RGB') not in ('RGB','RGB+ED'):
            raise ValueError('unsupported reference raster options')
        if not bool((p[:,2]>opts.get('near_plane',.01)).all()):raise ValueError('reference raster requires all points in front of near plane')
        order=p[:,2].argsort(stable=True);p,q,s,o,c=(v[order] for v in (p,q,s,o,c));z=p[:,2]
        k=K[0];uv=(p@k.T)[:,:2]/z[:,None]
        J=k[:2,:].expand(len(p),2,3).clone()/z[:,None,None];J[:,:,2]-=uv/z[:,None]
        R=_rotation(q/q.norm(dim=1,keepdim=True))*s[:,None,:];A=J@R;cov=A@A.transpose(1,2)+.3*torch.eye(2,device=p.device,dtype=p.dtype)
        yy,xx=torch.meshgrid(torch.arange(h,device=p.device,dtype=p.dtype)+.5,torch.arange(w,device=p.device,dtype=p.dtype)+.5,indexing='ij')
        delta=torch.stack((xx,yy),-1)[None]-uv[:,None,None,:]
        inv=torch.linalg.inv(cov);power=torch.einsum('nhwi,nij,nhwj->nhw',delta,inv,delta)
        a=(o[:,None,None]*torch.exp(-.5*power)).clamp(0,.999)
        a=torch.where(power<=9,a,0.)
        T=torch.cat((torch.ones_like(a[:1]),torch.cumprod(1-a,0)[:-1]),0);weight=T*a
        alpha=weight.sum(0);rgb=torch.einsum('nhw,nc->hwc',weight,c)
        if opts.get('render_mode')=='RGB+ED':
            ed=(weight*z[:,None,None]).sum(0)/alpha.clamp_min(1e-10)
            rgb=torch.cat((rgb,ed[...,None]),-1)
        return rgb[None],alpha[None,...,None],{}

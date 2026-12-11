"""Device-native, bounded footprint evidence for candidate selection.

Camera-space +Z, integer pixel centers, physical scales and WXYZ quats.
A sampled depth prior is not ground truth or first-surface raster visibility.
Unsupported footprints fail closed; this diagnostic never edits Gaussians.
"""
import math
import torch

# Status codes are part of the exported NPZ contract.
STATUS = {0:'invalid',1:'unsupported',2:'discontinuity',3:'depth_mismatch',4:'supported'}


def _rotation(q):
    w,x,y,z=q.unbind(-1)
    return torch.stack((1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y),
                        2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x),
                        2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)),dim=-1).reshape(-1,3,3)


@torch.no_grad()
def footprint_confidence(means, scales, quats, depth, K, *, batch=8192,
                         radius=2., max_extent=9., plane_tolerance=.025,
                         center_tolerance=.05):
    """Return per-Gaussian tensors on input device, in original row order.

    Three concentric rings, 49 samples. Only complete bilinear depth support
    is accepted. An affine inverse-depth fit tolerates sloped planes. The
    largest semiaxis is capped to avoid sparse sampling of large footprints.
    No certification between sample points or of hidden surfaces is implied.
    """
    if (type(batch) is not int or batch<1 or batch>65536 or
        not all(math.isfinite(x) and x>0 for x in (radius,max_extent,plane_tolerance,center_tolerance))
        or max_extent>9):
        raise ValueError('invalid footprint settings')
    n=len(means); device=means.device; dtype=means.dtype
    if dtype not in (torch.float32,torch.float64) or means.shape!=(n,3) or scales.shape!=(n,3) or quats.shape!=(n,4) or depth.ndim!=2 or min(depth.shape)<2 or K.shape!=(3,3):
        raise ValueError('invalid footprint shapes or precision')
    if any(v.device!=device or v.dtype!=dtype for v in (scales,quats,depth,K)):
        raise ValueError('footprint tensors must share device and precision')
    if not bool(torch.isfinite(K).all()) or not bool((K[2]==K.new_tensor([0,0,1])).all()) or not bool(K[1,0]==0) or not bool((K.diagonal()[:2]>0).all()):
        raise ValueError('invalid pinhole intrinsics')
    unit=means.new_tensor([(0.,0.)]+[(radius*r/3*math.cos(2*math.pi*i/(8*r)),radius*r/3*math.sin(2*math.pi*i/(8*r))) for r in range(1,4) for i in range(8*r)])
    # Symmetric rings give mutually orthogonal constant, x and y columns.
    A=torch.cat((torch.ones_like(unit[:,:1]),unit),dim=1)
    fit=A/A.square().sum(dim=0)
    valid=torch.isfinite(depth)&(depth>0)
    inv=torch.where(valid,depth.reciprocal(),0.)
    image=torch.stack((inv,valid.to(dtype)))[None]
    h,w=depth.shape
    status=torch.zeros(n,device=device,dtype=torch.uint8)
    confidence=means.new_zeros(n)
    plane_error=means.new_full((n,),float('nan'))
    center_error=plane_error.clone(); extent=plane_error.clone()
    for start in range(0,n,batch):
        p=means[start:start+batch]; s=scales[start:start+batch]; q=quats[start:start+batch]
        ok=torch.isfinite(p).all(1)&(p[:,2]>0)&torch.isfinite(s).all(1)&(s>0).all(1)&torch.isfinite(q).all(1)&((q.norm(dim=1)-1).abs()<=1e-4)
        # Sanitize invalid rows before linear algebra (avoid device-wide failure).
        p=torch.where(ok[:,None],p,p.new_tensor([0,0,1])); s=torch.where(ok[:,None],s,torch.ones_like(s)); q=torch.where(ok[:,None],q,q.new_tensor([1,0,0,0]))
        z=p[:,2]; xy=p[:,:2]@K[:2,:2].T
        j=torch.cat((K[:2,:2].expand(len(p),2,2)/z[:,None,None],-xy[:,:,None]/z[:,None,None].square()),dim=2)
        root=j@(_rotation(q)*s[:,None,:]); cov=root@root.transpose(1,2)
        finite=torch.isfinite(cov).all((1,2)); ok=ok&finite
        cov=torch.where(ok[:,None,None],cov,torch.eye(2,device=device,dtype=dtype))
        # Unique symmetric 2x2 covariance square root; avoids eigenvector
        # ambiguity for circular footprints and batched eigensolver syncs.
        norm=cov.abs().amax((1,2))
        norm=torch.where(norm>0,norm,1.)
        c=cov/norm[:,None,None]
        a,b,d0=c[:,0,0],c[:,0,1],c[:,1,1]
        det=a*d0-b.square(); tr=a+d0
        ok=ok&(det>0)&(a>0)&(d0>0)&torch.isfinite(det)
        disc=torch.sqrt((a-d0).square()+4*b.square())
        size=radius*(norm*(tr+disc)*.5).clamp_min(0).sqrt()
        ok=ok&torch.isfinite(size)
        extent[start:start+len(p)]=torch.where(ok,size,float('nan'))
        sd=det.clamp_min(0).sqrt()
        basis=(c+sd[:,None,None]*torch.eye(2,device=device,dtype=dtype))* (norm.sqrt()/(tr+2*sd).clamp_min(torch.finfo(dtype).tiny).sqrt())[:,None,None]
        uv=xy/z[:,None]+K[:2,2]
        samples=uv[:,None,:]+unit@basis.transpose(1,2)
        # Avoid overflow in grid normalization and reject out-of-image points.
        inside=torch.isfinite(samples).all((1,2))&((samples[...,0]>=0)&(samples[...,0]<=w-1)&(samples[...,1]>=0)&(samples[...,1]<=h-1)).all(1)
        grid=samples*means.new_tensor([2/(w-1),2/(h-1)])-1
        grid=torch.where(torch.isfinite(grid),grid,2.).clamp(-2,2)
        sampled=torch.nn.functional.grid_sample(image,grid[None],mode='bilinear',padding_mode='zeros',align_corners=True)[0]
        iz,support=sampled.unbind(0)
        good=ok&inside&(size<=max_extent)&(support>=1-1e-6).all(1)&(iz>0).all(1)&torch.isfinite(iz).all(1)
        iz=torch.where(good[:,None],iz,torch.ones_like(iz)); rel=iz/iz[:,:1]
        pred=(rel@fit)@A.T
        err=((pred-rel).abs()/rel).amax(1)
        ce=(z.log()+iz[:,0].log()).abs()
        good=good&torch.isfinite(err)&torch.isfinite(ce)
        planar=good&(err<=plane_tolerance)
        accepted=planar&(ce<=center_tolerance)
        sl=slice(start,start+len(p)); st=ok.to(torch.uint8)
        st=torch.where(good,2,st); st=torch.where(planar,3,st); st=torch.where(accepted,4,st)
        status[sl]=st; plane_error[sl]=torch.where(good,err,float('nan')); center_error[sl]=torch.where(good,ce,float('nan'))
        confidence[sl]=torch.where(accepted,torch.exp(-.5*((err/plane_tolerance).square()+(ce/center_tolerance).square())),0.)
    return dict(footprint_status=status,geometric_confidence=confidence,plane_error=plane_error,center_log_error=center_error,projected_extent_px=extent)


@torch.no_grad()
def rank_candidates(evidence, visible_mass, weighted_residual):
    """Absolute residual priority and separate visibility, never a split command."""
    c=evidence['geometric_confidence']
    if visible_mass.shape!=c.shape or weighted_residual.shape!=c.shape or any(v.device!=c.device or v.dtype!=c.dtype for v in (visible_mass,weighted_residual)):
        raise ValueError('incompatible contribution arrays')
    if not bool(torch.isfinite(c).all() and torch.isfinite(visible_mass).all() and torch.isfinite(weighted_residual).all()) or bool((c<0).any() or (c>1).any() or (visible_mass<0).any() or (weighted_residual<0).any()):
        raise ValueError('invalid contribution evidence')
    return torch.where(visible_mass>0,c*weighted_residual,0.)

"""GPU-first multidimensional evidence, not a scalar geometry certificate.

Camera XYZ right/down/forward, axial Z, integer pixel centers. Depth and
normal observations are correlated priors. Bounds cover a chosen finite
ellipsoid (not the rasterizer's infinite Gaussian tails or filter).
"""
import math
import torch
import torch.nn.functional as F
from adaptive_confidence import _rotation


def _unit(n):
    length=n.norm(dim=-1,keepdim=True)
    valid=torch.isfinite(n).all(-1)&torch.isfinite(length[...,0])&(length[...,0]>1e-8)
    n=torch.where(valid[...,None],n/length.clamp_min(1e-8),0.)
    return n,valid


def _facing(n,K):
    h,w=n.shape[:2]
    y=torch.arange(h,device=n.device,dtype=n.dtype)[:,None]-K[1,2]
    x=torch.arange(w,device=n.device,dtype=n.dtype)[None,:]-K[0,2]
    ry=y/K[1,1]; rx=(x-K[0,1]*ry)/K[0,0]
    dot=n[...,0]*rx+n[...,1]*ry+n[...,2]
    return torch.where((dot>0)[...,None],-n,n)


def perspective_normal(du,dv,inv_z,x,y,K):
    """Perspective inverse axial-Z derivatives; x/y relative to principal point."""
    return _unit(torch.stack((-K[0,0]*du,-K[0,1]*du-K[1,1]*dv,-inv_z+x*du+y*dv),-1))


def _depth_fields(depth,K,normal_jump):
    valid=torch.isfinite(depth)&(depth>0)
    safe=torch.where(valid,depth,1.)
    log=safe.log(); inv=safe.reciprocal()
    valid=valid&torch.isfinite(inv)
    # Adjacent log-Z jumps are observations, not a discontinuity classifier.
    dx=torch.where(valid[:,1:]&valid[:,:-1],(log[:,1:]-log[:,:-1]).abs(),0.)
    dy=torch.where(valid[1:]&valid[:-1],(log[1:]-log[:-1]).abs(),0.)
    edge=torch.maximum(torch.maximum(F.pad(dx,(1,0)),F.pad(dx,(0,1))),
                       torch.maximum(F.pad(dy,(0,0,1,0)),F.pad(dy,(0,0,0,1))))
    if min(depth.shape)<3:
        return valid,edge,depth.new_zeros((*depth.shape,3))
    # Perspective plane normal from derivatives of inverse axial depth.
    # Central stencil is intentionally masked at missing data or large jumps.
    du=(inv[1:-1,2:]-inv[1:-1,:-2])*.5
    dv=(inv[2:,1:-1]-inv[:-2,1:-1])*.5
    x=torch.arange(1,depth.shape[1]-1,device=depth.device,dtype=depth.dtype)[None,:]-K[0,2]
    y=torch.arange(1,depth.shape[0]-1,device=depth.device,dtype=depth.dtype)[:,None]-K[1,2]
    n,ok=perspective_normal(du,dv,inv[1:-1,1:-1],x,y,K)
    ok=ok&valid[1:-1,1:-1]&valid[1:-1,:-2]&valid[1:-1,2:]&valid[:-2,1:-1]&valid[2:,1:-1]&(edge[1:-1,1:-1]<=normal_jump)
    n=F.pad(torch.where(ok[...,None],n,0.).permute(2,0,1),(1,1,1,1)).permute(1,2,0)
    return valid,edge,n


def _pyramid(valid,edge):
    # Max pooling retains single-pixel extrema, unlike average mipmaps.
    # Ceil-mode retains odd-sized border tiles. Out-of-image is checked separately.
    levels=[torch.stack((edge,(~valid).to(edge.dtype)))[None]]
    while max(levels[-1].shape[-2:])>1:
        h,w=levels[-1].shape[-2:]
        k=(min(2,h),min(2,w))
        levels.append(F.max_pool2d(levels[-1],k,k,ceil_mode=True))
    # Flatten the pyramid once. Variable-level queries then use a single
    # vectorized gather rather than launching a kernel per level per batch.
    shapes=[v.shape[-2:] for v in levels]
    offsets=[0]
    for h,w in shapes[:-1]:offsets.append(offsets[-1]+h*w)
    packed=torch.cat([v[0].reshape(2,-1) for v in levels],dim=1)
    return packed,torch.tensor(shapes,device=edge.device),torch.tensor(offsets,device=edge.device)


def _query(pyramid,lo,hi):
    # At chosen level cell width >= inclusive AABB width; <=4 cells cover box.
    packed,shapes,offsets=pyramid
    span=(hi-lo+1).amax(1).clamp_min(1)
    level=span.to(torch.float32).log2().ceil().long().clamp_max(len(shapes)-1)
    divisor=torch.bitwise_left_shift(torch.ones_like(level),level)
    a=lo//divisor[:,None]; b=hi//divisor[:,None]
    h,w=shapes[level].unbind(1); offset=offsets[level]
    x0=torch.minimum(a[:,0].clamp_min(0),w-1); x1=torch.minimum(b[:,0].clamp_min(0),w-1)
    y0=torch.minimum(a[:,1].clamp_min(0),h-1); y1=torch.minimum(b[:,1].clamp_min(0),h-1)
    i=torch.stack((offset+y0*w+x0,offset+y0*w+x1,offset+y1*w+x0,offset+y1*w+x1),dim=1)
    return packed[:,i].amax(2).T


def _sample_normals(n,ix,iy,inside):
    s=n[iy,ix]; ok=inside&(s.norm(dim=-1)>.5)
    v=torch.where(ok[...,None],s,0.)
    count=ok.sum(1); mean=v.sum(1)/count.clamp_min(1)[:,None]
    # Angular dispersion, not curvature in metric units. A single sample
    # cannot establish variation; leave it unknown.
    dispersion=(1-mean.norm(dim=-1)).clamp(0,1)
    return s[:,0],ok[:,0],count,torch.where(count>=3,dispersion,float('nan'))


@torch.no_grad()
def surface_evidence(means,scales,quats,depth,K,*,normal_map=None,normal_uncertainty=None,batch=8192,radius=2.,normal_jump=.05):
    """Independent evidence channels; NaN means unavailable, never zero error.

    Coarse conservative bounds inspect every depth pixel within covered tiles;
    nine normal samples are a separate, sparse diagnostic of orientation.
    """
    n=len(means); dtype=means.dtype; device=means.device
    if dtype not in (torch.float32,torch.float64) or means.shape!=(n,3) or scales.shape!=(n,3) or quats.shape!=(n,4) or depth.ndim!=2 or min(depth.shape)<2 or K.shape!=(3,3):
        raise ValueError('invalid surface input shapes or precision')
    if any(v.device!=device or v.dtype!=dtype for v in (scales,quats,depth,K)):
        raise ValueError('surface inputs must share device and precision')
    if type(batch) is not int or not 1<=batch<=65536 or not all(math.isfinite(v) and v>0 for v in (radius,normal_jump)):
        raise ValueError('invalid surface settings')
    if not bool(torch.isfinite(K).all() and (K[2]==K.new_tensor([0,0,1])).all() and K[1,0]==0 and (K.diagonal()[:2]>0).all()):
        raise ValueError('invalid intrinsics')
    h,w=depth.shape
    valid,edge,dn=_depth_fields(depth,K,normal_jump)
    levels=_pyramid(valid,edge)
    from geometry_sampler import GeometrySampler
    center_sampler=GeometrySampler(depth,[[1,0,0],[0,1,0]],jump=normal_jump if normal_jump<=.25 else .25)
    en=None
    if normal_map is not None:
        if normal_map.shape!=(h,w,3) or normal_map.device!=device or normal_map.dtype!=dtype:
            raise ValueError('normal map must be aligned on depth grid')
        en,_=_unit(normal_map); en=_facing(en,K)
    if normal_uncertainty is not None:
        if en is None or normal_uncertainty.shape!=(h,w) or normal_uncertainty.device!=device or normal_uncertainty.dtype!=dtype:
            raise ValueError('normal uncertainty must align with external normals')
    keys=('surface_center_log_error','surface_center_log_error_subpixel','footprint_max_log_jump_bound','footprint_missing_bound','depth_normal_dispersion','external_normal_dispersion','normal_source_angle_deg','gs_depth_normal_angle_deg','gs_external_normal_angle_deg','sigma_normal_m','sigma_camera_z_m','relative_axial_support','external_normal_uncertainty')
    out={k:means.new_full((n,),float('nan')) for k in keys}
    for k in ('depth_normal','external_normal','gs_normal'):out[k]=means.new_full((n,3),float('nan'))
    for k in ('depth_normal_samples','external_normal_samples'):out[k]=torch.zeros(n,device=device,dtype=torch.uint8)
    for k in ('surface_input_valid','footprint_bound_valid','support_crosses_camera'):out[k]=torch.zeros(n,device=device,dtype=torch.bool)
    # Center + 8 points on a 2D ellipse, used only for angular dispersion.
    unit=means.new_tensor([(0.,0.)]+[(radius*math.cos(i*math.pi/4),radius*math.sin(i*math.pi/4)) for i in range(8)])
    def angle(a,b,ok):
        return torch.where(ok,torch.rad2deg(torch.acos((a*b).sum(-1).clamp(-1,1))),float('nan'))
    for start in range(0,n,batch):
        sl=slice(start,min(n,start+batch)); p=means[sl]; s=scales[sl]; q=quats[sl]
        ok=torch.isfinite(p).all(1)&(p[:,2]>0)&torch.isfinite(s).all(1)&(s>0).all(1)&torch.isfinite(q).all(1)&((q.norm(dim=1)-1).abs()<=1e-4)
        p=torch.where(ok[:,None],p,p.new_tensor([0,0,1])); s=torch.where(ok[:,None],s,1.); q=torch.where(ok[:,None],q,q.new_tensor([1,0,0,0]))
        R=_rotation(q); root=R*s[:,None,:]; z=p[:,2]
        axial=root[:,2,:].norm(dim=1); rel=radius*axial/z
        xy=p[:,:2]@K[:2,:2].T; uv=xy/z[:,None]+K[:2,2]
        j=torch.cat((K[:2,:2].expand(len(p),2,2)/z[:,None,None],-xy[:,:,None]/z[:,None,None].square()),2)
        pr=j@root; cov=pr@pr.transpose(1,2)
        ok=ok&torch.isfinite(cov).all((1,2))&torch.isfinite(rel)&torch.isfinite(uv).all(1)
        # Exact conservative perspective AABB for finite radius ellipsoid:
        # delta_uv = J delta_p * z/(z+delta_z), with z+delta_z >= z-r*sigma_z.
        half=radius*pr.norm(dim=2)/(1-rel).clamp_min(torch.finfo(dtype).eps)[:,None]
        lo=uv-half; hi=uv+half
        bound=ok&(rel<1)&torch.isfinite(lo).all(1)&torch.isfinite(hi).all(1)&(lo>=0).all(1)&(hi<=uv.new_tensor([w-1,h-1])).all(1)
        l=torch.floor(torch.where(bound[:,None],lo,0.)).long(); u=torch.ceil(torch.where(bound[:,None],hi,0.)).long()
        stats=_query(levels,l,u)
        out['surface_input_valid'][sl]=ok; out['footprint_bound_valid'][sl]=bound
        out['support_crosses_camera'][sl]=ok&(rel>=1)
        out['sigma_camera_z_m'][sl]=torch.where(ok,axial,float('nan'))
        out['relative_axial_support'][sl]=torch.where(ok,rel,float('nan'))
        out['footprint_max_log_jump_bound'][sl]=torch.where(bound,stats[:,0],float('nan'))
        out['footprint_missing_bound'][sl]=torch.where(bound,stats[:,1],float('nan'))
        # Stable triangular covariance root; sparse samples are not a coverage proof.
        cov=torch.where(ok[:,None,None],cov,torch.eye(2,device=device,dtype=dtype))
        a=cov[:,0,0].clamp_min(torch.finfo(dtype).tiny).sqrt(); b=cov[:,1,0]/a
        c=(cov[:,1,1]-b.square()).clamp_min(0).sqrt()
        basis=torch.stack((a,torch.zeros_like(a),b,c),-1).reshape(-1,2,2)
        pixels=uv[:,None,:]+unit@basis.transpose(1,2)
        inside=ok[:,None]&(rel<1)[:,None]&torch.isfinite(pixels).all(2)&(pixels>=0).all(2)&(pixels<=uv.new_tensor([w-1,h-1])).all(2)
        ij=torch.where(inside[...,None],pixels,0.).round().long(); ix,iy=ij.unbind(-1)
        # Collapse duplicated rounded locations before computing dispersion.
        flat=iy*w+ix
        duplicate=(flat[:,:,None]==flat[:,None,:])&inside[:,None,:]&torch.ones((9,9),device=device,dtype=torch.bool).tril(-1)[None]
        inside=inside&~duplicate.any(-1)
        center=inside[:,0]&valid[iy[:,0],ix[:,0]]
        dz=depth[iy[:,0],ix[:,0]]
        out['surface_center_log_error'][sl]=torch.where(center,(z.log()-dz.log()).abs(),float('nan'))
        sub=center_sampler.sample(torch.where(ok[:,None]&(rel<1)[:,None],uv,float('nan')))
        out['surface_center_log_error_subpixel'][sl]=torch.where(sub['valid'],(z.log()-sub['depth'].log()).abs(),float('nan'))
        d0,dok,dc,dd=_sample_normals(dn,ix,iy,inside)
        out['depth_normal'][sl]=torch.where(dok[:,None],d0,float('nan')); out['depth_normal_samples'][sl]=dc.to(torch.uint8); out['depth_normal_dispersion'][sl]=dd
        # Smallest axis is only an orientation cue if clearly distinguished.
        ss,order=s.sort(dim=1); g=R.gather(2,order[:,:1,None].transpose(1,2).expand(-1,3,1)).squeeze(-1)
        g=torch.where(((g*p).sum(1)>0)[:,None],-g,g)
        gok=ok&(ss[:,0]<.5*ss[:,1])
        out['gs_normal'][sl]=torch.where(gok[:,None],g,float('nan'))
        out['gs_depth_normal_angle_deg'][sl]=angle(g,d0,gok&dok)
        thickness=(root.transpose(1,2)@d0[:,:,None]).squeeze(2).norm(dim=1)
        out['sigma_normal_m'][sl]=torch.where(dok,thickness,float('nan'))
        if en is not None:
            e0,eok,ec,ed=_sample_normals(en,ix,iy,inside)
            out['external_normal'][sl]=torch.where(eok[:,None],e0,float('nan')); out['external_normal_samples'][sl]=ec.to(torch.uint8); out['external_normal_dispersion'][sl]=ed
            out['normal_source_angle_deg'][sl]=angle(d0,e0,dok&eok)
            out['gs_external_normal_angle_deg'][sl]=angle(g,e0,gok&eok)
            if normal_uncertainty is not None:
                eu=normal_uncertainty[iy[:,0],ix[:,0]]
                out['external_normal_uncertainty'][sl]=torch.where(eok&torch.isfinite(eu)&(eu>=0),eu,float('nan'))
    return out

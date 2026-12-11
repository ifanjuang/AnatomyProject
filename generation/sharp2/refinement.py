"""Experimental image-guided splitting of visible camera-space Gaussians."""
import math

def refine(g, rgb, focal, depth=None, budget=2500000):
    import torch
    from dataclasses import replace
    xyz=g.mean_vectors[0]; n=len(xyz); h,w=rgb.shape[:2]
    # No enrichment below the native SHARP sampling resolution.
    if max(h,w)<=1536 or n>=budget: return g
    device=xyz.device
    image=torch.as_tensor(rgb,device=device).float()/255
    z=xyz[:,2]; safe=z.clamp_min(1e-6)
    u=(focal*xyz[:,0]/safe+(w-1)/2).round().long(); v=(focal*xyz[:,1]/safe+(h-1)/2).round().long()
    valid=(z>0)&torch.isfinite(z)&(u>=2)&(u<w-2)&(v>=2)&(v<h-2)
    u=u.clamp(2,w-3); v=v.clamp(2,h-3)
    # Reject hidden layers using a coarse z buffer; never delete them.
    bw=(w+3)//4; bh=(h+3)//4; cell=(v//4)*bw+u//4
    zb=torch.full((bw*bh,),float('inf'),device=device); zb.scatter_reduce_(0,cell[valid],z[valid],reduce='amin',include_self=True)
    valid &= z<=zb[cell]*1.015
    if depth is not None:
        d=torch.as_tensor(depth,device=device); dh,dw=d.shape
        du=(u.float()*dw/w).long().clamp(0,dw-1); dv=(v.float()*dh/h).long().clamp(0,dh-1)
        center=d[dv,du]; valid &= torch.isfinite(center)&(center>0)&((z-center).abs()<center*.05)
    gx=(image[v,u+1]-image[v,u-1]).abs().mean(-1); gy=(image[v+1,u]-image[v-1,u]).abs().mean(-1)
    footprint=g.singular_values[0].amax(-1)*focal/safe
    score=(gx+gy)*footprint.clamp(max=12)
    valid &= (footprint>1.5)&(gx+gy>.025)&torch.isfinite(score)
    ids=torch.where(valid)[0]; limit=min(len(ids),budget-n)
    if not limit: return g
    ids=ids[torch.topk(score[ids],limit).indices]
    # Split along the largest local covariance axis, quaternion convention wxyz.
    q=g.quaternions[0,ids]; q=q/q.norm(dim=-1,keepdim=True).clamp_min(1e-8)
    s=g.singular_values[0,ids]; axis=s.argmax(-1); e=torch.nn.functional.one_hot(axis,3).to(q.dtype)
    qv=q[:,1:]; t=2*torch.cross(qv,e,dim=-1); direction=e+q[:,:1]*t+torch.cross(qv,t,dim=-1)
    delta=direction*s.gather(1,axis[:,None])*.5
    # Preserve the parent's color; no unverified color-space conversion.
    keep=torch.ones(n,dtype=torch.bool,device=device); keep[ids]=False
    updates={}
    for name in ('mean_vectors','singular_values','quaternions','colors','opacities'):
        a=getattr(g,name)[0]; b=a[ids].clone(); c=b.clone()
        if name=='mean_vectors': b-=delta; c+=delta
        elif name=='singular_values':
            b.scatter_(1,axis[:,None],s.gather(1,axis[:,None])*math.sqrt(.75)); c=b.clone()
        elif name=='opacities': b=1-torch.sqrt(1-b.clamp(0,1)); c=b.clone()
        updates[name]=torch.cat((a[keep],b,c),dim=0).unsqueeze(0)
    return g._replace(**updates) if hasattr(g,'_replace') else replace(g,**updates)

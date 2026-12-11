"""One bounded, differentiable local proposal step; no inferred normal relief.
Colors are held fixed for gradient construction, then independently refitted
by the caller. All candidate states must pass external surface/render gates.
"""
import numpy as np
import torch
from adaptive_confidence import _rotation


def propose_geometry(state, rows, normals, render, target, mask, *, device='cpu', solver='gradient', diagnostics=None, max_lm_bytes=128*1024**2):
    """Yield up to three gradient patches plus one opt-in LM patch, not commitments.

    render(means,quats,scales,opacities,colors) -> HWC RGB, with all
    occluders retained. Positions are tangent to observed normals, bounded
    in the initial covariance metric. Normal-axis scale and quats are fixed.
    """
    if solver not in ('gradient','lm') or type(max_lm_bytes) is not int or max_lm_bytes<=0:raise ValueError('invalid geometry solver settings')
    if diagnostics is None:diagnostics={}
    diagnostics.update(solver=solver,lm_status='not_requested' if solver=='gradient' else 'no_gradient',lm_probe_calls=0,lm_trial_calls=0)
    rows=np.asarray(rows)
    if rows.ndim!=1 or rows.dtype.kind not in 'iu' or not 1<=len(rows)<=4 or len(np.unique(rows))!=len(rows) or np.any(rows<0) or np.any(rows>=len(state['ids'])):
        raise ValueError('invalid geometry selection')
    n=np.asarray(normals)
    if n.shape!=(len(rows),3) or not np.isfinite(n).all() or not np.allclose(np.linalg.norm(n,axis=1),1.,atol=1e-4):
        raise ValueError('invalid geometry normals')
    def t(x):return torch.as_tensor(x,device=device,dtype=torch.float32)
    p,q,s,o,c=[t(state[k]) for k in ('means','quats','scales','opacities','colors')]
    idx=torch.as_tensor(rows,device=device,dtype=torch.long); n=t(n); n=n/n.norm(dim=1,keepdim=True)
    R=_rotation(q[idx]); a=s[idx]; base=p[idx]; alpha=o[idx]
    # Protect the shortest (normal) axis even for nearly isotropic GS.
    tang=(torch.abs(torch.einsum('nki,nk->ni',R,n))<=.45)
    tang.scatter_(1,a.argmin(1,keepdim=True),False)
    if bool(((alpha<.0001)|(alpha>.9999)).any()):
        diagnostics['lm_status']='saturated_opacity';return
    logit=torch.logit(alpha.clamp(.0001,.9999))
    def decode(u):
        d=(R@(a*u[:,:3])[...,None])[...,0]
        d=d-(d*n).sum(1,keepdim=True)*n
        metric=((R.transpose(1,2)@d[...,None])[...,0]/a).norm(dim=1,keepdim=True)
        d=.25*d/metric.clamp_min(1.)
        scale=a*torch.exp(.12*u[:,3:6]*tang)
        opacity=(alpha+(torch.sigmoid(logit+.15*u[:,6])-torch.sigmoid(logit))).clamp(.0001,.9999)
        return base+d,scale,opacity
    def render_u(u):
        pp,ss,oo=decode(u)
        return render(p.index_copy(0,idx,pp),q,s.index_copy(0,idx,ss),o.index_copy(0,idx,oo),c)
    with torch.enable_grad():
        u=torch.zeros((len(rows),7),device=device,requires_grad=True)
        rgb=render_u(u)
        if rgb.shape!=target.shape or mask.shape!=target.shape[:2] or not bool(mask.any()):raise ValueError('invalid geometry raster/target')
        loss=(rgb[mask]-target[mask]).square().mean()
        if not loss.requires_grad or not bool(torch.isfinite(loss)):return
        grad=torch.autograd.grad(loss,u,allow_unused=True)[0]
    if grad is None or not bool(torch.isfinite(grad).all()) or float(grad.abs().max())<=1e-12:return
    # Separate blocks keep opacity/size units from dominating positions.
    with torch.no_grad():
        blocks=[]
        for b in (grad[:,:3],grad[:,3:6],grad[:,6:]):
            blocks.append(-b/b.abs().max().clamp_min(1e-12))
        step=torch.cat(blocks,1).clamp(-1,1)
        position=step.clone();position[:,3:]=0
        variants=[('joint',step),('joint-half',step*.5),('position',position)]
        if solver=='lm':
            from local_lm import local_lm
            # Three disjoint directions from the existing normalized gradient.
            # Render new projections for each probe: frozen color cache cannot
            # represent geometry/opacity changes. No JVP/double backward assumed.
            dirs=[]
            for lo,hi in ((0,3),(3,6),(6,7)):
                d=torch.zeros_like(step);d[:,lo:hi]=step[:,lo:hi]
                if bool(d.any()):dirs.append(d)
            # Bound additional residual/J storage, not total renderer VRAM.
            N=int(mask.sum())*3; k=len(dirs)
            if N*(2*k+5)*target.element_size()>max_lm_bytes:
                diagnostics['lm_status']='memory_budget'
            elif k:
                basis=torch.stack(dirs);r=(rgb.detach()[mask]-target[mask]).reshape(-1)
                del rgb,loss,u,grad
                def residual(x):
                    v=torch.einsum('i,inj->nj',x,basis)
                    return (render_u(v)[mask]-target[mask]).reshape(-1)
                zero=step.new_zeros(k);h=.125
                # Central directional differences are more robust than a
                # one-sided estimate; count every additional raster call.
                J=r.new_empty((N,k))
                for i in range(k):
                    x=zero.clone();x[i]=h
                    J[:,i]=(residual(x)-residual(-x))/(2*h)
                    diagnostics['lm_probe_calls']+=2
                if bool(torch.isfinite(J).all()):
                    # No more than two trial renders. Original gradient
                    # alternatives remain available to the transaction.
                    result=local_lm(zero,r,J,residual,guard=lambda x:bool((x.abs()<=1.).all()),trust_radius=1.,max_trials=2)
                    diagnostics.update(lm_status=result.reason,lm_trial_calls=result.evaluations,lm_gain_ratio=result.gain_ratio if np.isfinite(result.gain_ratio) else None,lm_predicted_reduction=result.predicted_reduction,lm_loss_before=result.loss_before,lm_loss_after=result.loss_after,lm_directions=k)
                    if result.accepted:variants.insert(0,('lm',torch.einsum('i,inj->nj',result.x,basis)))
                else:diagnostics['lm_status']='nonfinite_linearization'
        seen=set()
        for name,v in variants:
            pp,ss,oo=decode(v)
            attrs={k:x.detach().cpu().numpy().astype(state[k].dtype) for k,x in [('means',pp),('scales',ss),('opacities',oo)]}
            # Keep zero-step attributes byte-identical (sigmoid(logit(a)) roundoff).
            for key,unchanged in [('opacities',v[:,6]==0),('scales',~((v[:,3:6]!=0)&tang).any(1)),('means',~(v[:,:3]!=0).any(1))]:
                unchanged=unchanged.cpu().numpy();attrs[key][unchanged]=state[key][rows][unchanged]
            signature=b''.join(x.tobytes() for x in attrs.values())
            if signature in seen or all(np.array_equal(x,state[k][rows]) for k,x in attrs.items()):continue
            seen.add(signature)
            yield name,attrs

"""Conservative radial graph projection, experimental single-view candidate.

Constrain the correction, not the native surface. Fixed rows are zero anchors.
No propagation across unknown/occlusion edges. The two signed envelopes are
shortest paths on the frozen 3D graph. The half budgets ensure their difference
also satisfies the edge bound. Per-row similarity is an explicit alternative to
hybrid covariance transport, not a certificate of a continuous 3D Jacobian.
"""
import numpy as np
import torch
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra


@torch.no_grad()
def graph(g, grid, f, hw, visible):
    from deformation_audit import audit
    maps={}
    audit(g,g,grid,f,hw,visible=visible,edge_maps=maps)
    ec=maps['edge_class'].numpy(); _,h,w=grid
    a,axis=np.nonzero(ec==5); b=a+np.where(axis==0,1,w)
    p=g.mean_vectors[0].detach().cpu().double().numpy()
    # Dimensionless log-factor gradient relative to the native chord, rather
    # than a fixed pixel radius. Keep both signs symmetric.
    dist=np.linalg.norm(p[b]-p[a],axis=1)
    radius=np.maximum(np.linalg.norm(p[a],axis=1),np.linalg.norm(p[b],axis=1))
    budget=.008*dist/np.maximum(radius,1e-12)
    return a.astype(np.int64),b.astype(np.int64),budget


def project(desired, allowed, edges):
    """Maximal nonnegative minorant per sign under half-edge Lipschitz bounds."""
    desired=np.asarray(desired,dtype=np.float64); allowed=np.asarray(allowed)
    a,b,c=edges;n=len(desired)
    if desired.shape!=(n,) or allowed.shape!=(n,) or allowed.dtype!=np.bool_ or not np.isfinite(desired).all():
        raise ValueError('invalid graph correction')
    if a.shape!=b.shape or a.shape!=c.shape or np.any(a<0) or np.any(b<0) or np.any(a>=n) or np.any(b>=n) or not np.isfinite(c).all() or np.any(c<=0):
        raise ValueError('invalid graph edges')
    # Isolated rows have no demonstrated continuity and remain fixed in this mode.
    connected=np.zeros(n,bool);connected[a]=True;connected[b]=True
    raw=np.where(allowed&connected,desired,0.)
    rows=np.concatenate((a,b,np.full(n,n,np.int64)))
    cols=np.concatenate((b,a,np.arange(n,dtype=np.int64)))
    def envelope(x):
        g=coo_matrix((np.concatenate((c*.5,c*.5,x)),(rows,cols)),shape=(n+1,n+1)).tocsr()
        return dijkstra(g,directed=True,indices=n)[:n]
    pos=envelope(np.maximum(raw,0.));neg=envelope(np.maximum(-raw,0.))
    value=pos-neg
    if not np.isfinite(value).all() or np.any(np.abs(value)>np.abs(raw)+1e-12) or np.any(value*raw< -1e-14) or np.any(value[~allowed]!=0) or np.any(np.abs(value[a]-value[b])>c+1e-12):
        raise ValueError('graph projection failed its fixed-edge contract')
    return value,dict(edges=len(a),isolated_allowed=int((allowed&~connected).sum()),
        attenuated_rows=int((np.abs(value)+1e-12<np.abs(desired)).sum()),
        raw_max_log=float(np.max(np.abs(desired),initial=0)),max_log=float(np.max(np.abs(value),initial=0)),
        max_edge_budget_ratio=float(np.max(np.abs(value[a]-value[b])/c,initial=0)),
        role='bounded radial similarity; graph projection not full covariance Jacobian')


@torch.no_grad()
def candidate(g, warp, allowed, edges, strength, footprint):
    from hybrid_transport_torch import TorchGuardedRay
    p=g.mean_vectors[0];ids=torch.where(allowed)[0]
    tw=TorchGuardedRay(warp,p.device)
    raw=torch.zeros(len(p),dtype=torch.float64,device=p.device)
    for i in range(0,len(ids),65536):
        rows=ids[i:i+65536];raw[rows]=tw.differential(p[rows].to(tw.dtype),strength)[0].log()
    movable=allowed.clone();rejected=0
    for retry in range(3):
        val,report=project(raw.cpu().numpy(),movable.cpu().numpy(),edges)
        fac=torch.as_tensor(np.exp(val),device=p.device,dtype=p.dtype)
        dest=torch.where(fac!=1)[0]
        if not len(dest):raise ValueError('no coherent graph correction remains')
        sub=g._replace(mean_vectors=g.mean_vectors[:,dest]*fac[None,dest,None],
            singular_values=g.singular_values[:,dest]*fac[None,dest,None],quaternions=g.quaternions[:,dest],
            colors=g.colors[:,dest],opacities=g.opacities[:,dest])
        ok=footprint(sub)
        if bool(ok.all()):
            result=g._replace(mean_vectors=g.mean_vectors*fac[None,:,None],singular_values=g.singular_values*fac[None,:,None])
            report.update(changed=len(dest),post_support_rejected=rejected,graph_reprojects=retry,similarity=len(dest))
            codes=torch.zeros(len(p),dtype=torch.uint8,device=p.device);codes[dest]=5
            return result,report,codes
        # Any newly protected row becomes a ZERO anchor BEFORE recomputing the
        # graph. Never move a subset of an already transported candidate.
        movable[dest[~ok]]=False;rejected+=int((~ok).sum())
    raise ValueError('coherent graph footprint did not stabilize')

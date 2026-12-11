"""Transactional 3D relief and continuity protection, with local retry seeds."""
import numpy as np
import torch
from relief_audit import audit, STRIDES, MIN_FEATURE_ANGLE, LOSS_FRACTION


def evaluate(before,after,grid,f,hw,visible,row_status=None):
    from deformation_audit import audit as continuity
    edges={}
    cr=continuity(before,after,grid,f,hw,visible=visible,edge_maps=edges)
    rr,rm=audit(before,after,grid,edges['edge_class'])
    # Detect invalid candidate chords too (otherwise they disappear from counts).
    old,new=rm['relief_native_turn_deg'],rm['relief_candidate_turn_deg']
    missing=np.isfinite(old)&~np.isfinite(new)
    bad=rm['relief_reduced']|rm['relief_increased']|missing
    gap=edges['new_3d_gap'].numpy()
    # Map ALL participating vertices, not only the middle of a bad chord.
    affected=np.zeros(len(old),bool);_,h,w=grid
    for axis,step in enumerate((1,w)):
        for k,stride in enumerate(STRIDES):
            ids=np.flatnonzero(bad[:,axis,k])
            for offset in range(-stride,stride+1):affected[ids+offset*step]=True
        ids=np.flatnonzero(gap[:,axis]);affected[ids]=True;affected[ids+step]=True
    causal={}
    if row_status is not None:
        codes=row_status.detach().cpu().numpy()
        if codes.shape!=(len(old),):raise ValueError('invalid diagnostic row status')
        # Associations, not causal proof. Include every row at an implicated
        # stencil, and distinguish moving/static edges and sigma involvement.
        moving=((before.mean_vectors[0]!=after.mean_vectors[0]).any(-1)).detach().cpu().numpy()
        causal=dict(affected_by_status={str(k):int(((codes==k)&affected).sum()) for k in range(7)},
            gap_mixed_movement=0,gap_both_moved=0,gap_sigma_involved=0)
        for axis,step in enumerate((1,w)):
            ids=np.flatnonzero(gap[:,axis]);b=ids+step
            causal['gap_mixed_movement']+=int((moving[ids]^moving[b]).sum())
            causal['gap_both_moved']+=int((moving[ids]&moving[b]).sum())
            causal['gap_sigma_involved']+=int(((codes[ids]==2)|(codes[b]==2)).sum())
        causal['status_legend']={'0':'static_or_identity','1':'jacobian','2':'sigma','3':'rejected','4':'invalid','5':'graph_similarity','6':'post_support_rejected'}
    reasons=[]
    if bad.any():reasons.append('native_turn_changed')
    if gap.any():reasons.append('new_native_3d_gap')
    return dict(accepted=not reasons,reasons=reasons,relief=rr,continuity=cr,
        changed_turn_stencils=int(bad.sum()),missing_turn_stencils=int(missing.sum()),
        affected_rows=int(affected.sum()),row_status_associations=causal,role='fixed native continuity proxy; no physical curvature guarantee'),affected


@torch.no_grad()
def retry_target(reference,target,active,K,baseline,affected):
    """Attenuate log correction in a bounded graph halo; recompute transport.

    Never interpolate Gaussian attributes or freeze arbitrary isolated rows.
    The ORIGINAL target still controls the final raster gate.
    """
    from relief_field import weights,graph_falloff
    if affected.shape!=(baseline.mean_vectors.shape[1],) or affected.dtype!=np.bool_:
        raise ValueError('invalid affected rows')
    p=baseline.mean_vectors[0,torch.as_tensor(affected,device=baseline.mean_vectors.device)]
    h,w=reference.shape
    uv=p[:,:2]/p[:,2,None]@K[:2,:2].T+K[:2,2]
    ij=uv.round().long();valid=(ij[:,0]>=0)&(ij[:,0]<w)&(ij[:,1]>=0)&(ij[:,1]<h)
    seeds=torch.zeros_like(active);xy=ij[valid];seeds[xy[:,1],xy[:,0]]=True;seeds &= active
    if not bool(seeds.any()):return None,None
    geom=weights(reference,target,K,active)
    taper=graph_falloff(active,geom['edge_x'],geom['edge_y'],geom['cost_x'],geom['cost_y'],feature=geom['feature'],seeds=seeds,boundaries=False)
    # At seed keep 25% of correction (not a hard displacement cut); blend to 1.
    attenuation=torch.where(active,.25+.75*taper,1.)
    delta=torch.where(active,(target/reference).log(),0.)
    new=torch.where(active,reference*(delta*attenuation).exp(),target)
    return new,attenuation

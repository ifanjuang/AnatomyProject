"""Experimental metric SE(3) graph. Poses map local camera coordinates to anchor.
Never mix these poses with unscaled VGGT depth or world coordinates.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares


def rigid(value):
    T=np.asarray(value,dtype=float)
    if T.shape!=(4,4) or not np.isfinite(T).all() or not np.allclose(T[3],[0,0,0,1],atol=1e-8):
        raise ValueError('invalid homogeneous transform')
    R=T[:3,:3]
    if not np.allclose(R.T@R,np.eye(3),atol=1e-5) or not np.isclose(np.linalg.det(R),1,atol=1e-5):
        raise ValueError('non-rigid transform')
    return T


def pack(T):
    return np.r_[Rotation.from_matrix(T[:3,:3]).as_rotvec(),T[:3,3]]


def unpack(x):
    T=np.eye(4); T[:3,:3]=Rotation.from_rotvec(x[:3]).as_matrix(); T[:3,3]=x[3:]; return T


def solve(view_count, edges, *, anchor=0):
    """Edges (a,b,initial,refined) map b to a, in meters; no Sim(3)."""
    if view_count<2 or not 0<=anchor<view_count: raise ValueError('invalid graph size')
    rows=[]; seen=set()
    for edge in edges:
        a,b,initial,refined=edge[:4]
        weight=float(edge[4]) if len(edge)==5 else 1.0
        if not np.isfinite(weight) or not 0<weight<=1: raise ValueError('invalid edge weight')
        if not (0<=a<view_count and 0<=b<view_count) or a==b: raise ValueError('invalid endpoint')
        key=tuple(sorted((a,b)))
        if key in seen: raise ValueError('duplicate edge')
        seen.add(key); rows.append((a,b,rigid(initial),rigid(refined),weight))
    rows.sort(key=lambda e:(-e[4],min(e[:2]),max(e[:2])))
    poses={anchor:np.eye(4)}
    for _ in range(view_count):
        for a,b,T,_,_ in rows:
            if a in poses and b not in poses: poses[b]=poses[a]@T
            elif b in poses and a not in poses: poses[a]=poses[b]@np.linalg.inv(T)
    if len(poses)!=view_count: return {'accepted':False,'reason':'disconnected_graph'}
    has_cycle=len(rows)>=view_count
    baseline=float(np.median([np.linalg.norm(T[:3,3]) for _,_,T,_,_ in rows]))
    if baseline<1e-8: return {'accepted':False,'reason':'degenerate_baseline'}
    ids=[i for i in range(view_count) if i!=anchor]; x0=np.concatenate([pack(poses[i]) for i in ids])
    def decode(x): return {anchor:np.eye(4),**{i:unpack(x[6*j:6*j+6]) for j,i in enumerate(ids)}}
    def residual(x, refined=True, weighted=False):
        P=decode(x); out=[]
        for a,b,T,U,w in rows:
            err=np.linalg.inv(U if refined else T)@np.linalg.inv(P[a])@P[b]
            v=pack(err); v[3:]/=baseline; out.extend(v*np.sqrt(w) if weighted else v)
        return np.asarray(out)
    result=least_squares(lambda x: residual(x,weighted=True),x0,loss='soft_l1',f_scale=.03,max_nfev=150)
    before=np.linalg.norm(residual(x0).reshape(-1,6),axis=1); after=np.linalg.norm(residual(result.x).reshape(-1,6),axis=1)
    initial_after=np.linalg.norm(residual(result.x,False).reshape(-1,6),axis=1)
    initial_before=np.linalg.norm(residual(x0,False).reshape(-1,6),axis=1)
    accepted=bool(result.success and np.isfinite(after).all() and np.mean(after**2)<=np.mean(before**2)+1e-12 and max(after)<=.08 and max(initial_after)<=max(.12,max(initial_before)+.03))
    return {'accepted':accepted,'requires_independent_validation':True,'has_cycle':has_cycle,'edge_weights':[{'a':a,'b':b,'weight':w} for a,b,_,_,w in rows],'reason':'ok' if accepted else 'quality_gate','anchor':anchor,'baseline_m':baseline,'before_rms':float(np.sqrt(np.mean(before**2))),'after_rms':float(np.sqrt(np.mean(after**2))),'max_residual':float(max(after)),'camera_to_world':{str(i):T.tolist() for i,T in decode(result.x if accepted else x0).items()}}


def transform_gaussians(means,covariances,T):
    T=rigid(T); R=T[:3,:3]; means=np.asarray(means); covariances=np.asarray(covariances)
    if means.ndim!=2 or means.shape[1]!=3 or covariances.shape!=(len(means),3,3): raise ValueError('invalid Gaussian shapes')
    if not np.isfinite(means).all() or not np.isfinite(covariances).all(): raise ValueError('nonfinite Gaussians')
    return means@R.T+T[:3,3], R@covariances@R.T


def audit_manifest(manifest, view_count):
    """Read only accepted SE3 reports; never promote the result automatically."""
    from multiview_graph import _load_report, _load_optional_json
    rows=[]
    for e in manifest.get('edges',[]):
        if not _load_report(e).get('accepted'): continue
        r=_load_optional_json(e.get('splatreg_report_data',e.get('splatreg_report')))
        if not r or not r.get('accepted') or r.get('transform')!='se3': continue
        gain=r.get('guard',{}).get('heldout_median_relative_gain')
        weight=1.0 if gain is None else float(np.clip(0.75+0.25*float(gain),0.25,1.0))
        rows.append((int(e.get('a',e.get('a_index'))),int(e.get('b',e.get('b_index'))),r['initial_transform_source_to_target'],r['refined_transform_source_to_target'],weight))
    return solve(view_count,rows)

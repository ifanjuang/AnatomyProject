"""Audit native Gaussian layers in camera coordinates (+Z forward).
NPZ contract: xyz[N,3], covariance[N,3,3] (linear units squared),
opacity[N] (activated), layer[N], K[3,3] at source resolution.
Layer IDs must come from the native exporter, never inferred from PLY order.
"""
import argparse
import json
import numpy as np
from camera_contract import intrinsics, projection_jacobian


def audit(xyz, covariance, opacity, layer, K):
    p, c, a, l, k = map(np.asarray, (xyz, covariance, opacity, layer, K))
    n = len(p)
    if p.shape != (n,3) or c.shape != (n,3,3) or a.shape != (n,) or l.shape != (n,) or k.shape != (3,3):
        raise ValueError('Invalid array shapes')
    if not all(np.isfinite(v).all() for v in (p,c,a,l,k)) or np.any(p[:,2]<=0) or np.any((a<0)|(a>1)):
        raise ValueError('Invalid camera-space Gaussian data')
    k=intrinsics(k)
    if np.any(l!=np.floor(l)): raise ValueError("layer IDs must be integers")
    if not np.allclose(c,c.transpose(0,2,1),rtol=1e-5,atol=1e-12):
        raise ValueError('Non-symmetric covariance')
    e = np.linalg.eigvalsh(c)
    if np.any(e<=0): raise ValueError('Non-positive covariance')
    z=p[:,2]; j=projection_jacobian(p,k)
    projected=j@c@j.transpose(0,2,1)
    s=np.sqrt(np.maximum(np.linalg.eigvalsh(projected),0))
    def stats(x): return dict(zip(('p05','p50','p95'),np.percentile(x,[5,50,95]).tolist()))
    return {str(int(i)):{'count':int(m.sum()),'depth':stats(z[m]),'opacity':stats(a[m]),'sigma_3d_axes':[stats(v[m]) for v in np.sqrt(e).T],'sigma_pixels_minor':stats(s[m,0]),'sigma_pixels_major':stats(s[m,1])} for i in np.unique(l) for m in [l==i]}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('npz'); args=parser.parse_args()
    with np.load(args.npz,allow_pickle=False) as data:
        print(json.dumps(audit(*(data[k] for k in ('xyz','covariance','opacity','layer','K'))),indent=2))


def audit_unlabelled(xyz, scales, quaternions, opacity, K):
    """Camera-space activated scales, scalar-first unit quaternion convention.
    No layer identity is inferred from flattened tensors.
    """
    from scipy.spatial.transform import Rotation
    p,s,q,a=map(np.asarray,(xyz,scales,quaternions,opacity))
    n=len(p)
    if s.shape!=(n,3) or q.shape!=(n,4) or a.shape!=(n,):
        raise ValueError('Invalid Gaussian parameter shapes')
    valid=np.isfinite(p).all(1)&(p[:,2]>0)&np.isfinite(s).all(1)&(s>0).all(1)&np.isfinite(q).all(1)&(np.linalg.norm(q,axis=1)>1e-8)&np.isfinite(a)&(a>=0)&(a<=1)
    if not valid.any(): raise ValueError('No valid Gaussians')
    rot=Rotation.from_quat(q[valid][:,[1,2,3,0]]).as_matrix()
    b=rot*s[valid,None,:]
    result=audit(p[valid],b@b.transpose(0,2,1),a[valid],np.zeros(valid.sum(),dtype=int),K)['0']
    return dict(layer_identity='unavailable',total=n,invalid=int((~valid).sum()),aggregate=result)

"""Conservative multiscale normal candidate on an organized native XYZ grid.

No changes to centers, sample support, covariance eigenvalues, color or alpha.
Robust weighted PCA with disjoint fit/check stencils. The check is within the
same observation, not an independent view or proof of true surface normals.
"""
import numpy as np
from scipy.ndimage import distance_transform_cdt
from scipy.spatial.transform import Rotation


def refine(data, hw, stride=1, *, radii=(1,2,4,8), batch=4096,
           max_turn_deg=25., scale_turn_deg=12., plane_limit=.12):
    p=np.asarray(data['means']); n=np.asarray(data['normal']); uv=np.asarray(data['uv'])
    q=np.asarray(data['quats']); s=np.asarray(data['scales'])
    if (p.ndim!=2 or p.shape[1]!=3 or n.shape!=p.shape or q.shape!=(len(p),4)
            or s.shape!=p.shape or uv.shape!=(len(p),2) or not len(p)
            or not np.isfinite(p).all() or not (p[:,2]>0).all()
            or not np.isfinite(q).all() or not np.isfinite(s).all() or not (s>0).all()
            or not np.allclose(np.linalg.norm(n,axis=1),1,atol=1e-4,rtol=0)
            or not np.allclose(np.linalg.norm(q,axis=1),1,atol=1e-4,rtol=0)):
        raise ValueError('invalid native surface')
    if (type(stride)!=int or stride<1 or type(batch)!=int or not 1<=batch<=65536
            or not radii or tuple(sorted(set(radii)))!=tuple(radii)
            or any(type(r)!=int or r not in (1,2,4,8) for r in radii)
            or not 0<max_turn_deg<=45 or not 0<scale_turn_deg<=max_turn_deg
            or not 0<plane_limit<=.25):
        raise ValueError('invalid refinement settings')
    h,w=hw
    if (min(h,w)<1 or h*w>16_000_000 or uv.dtype.kind not in 'iu'
            or (uv<0).any() or (uv[:,0]>=w).any() or (uv[:,1]>=h).any()
            or (uv%stride).any()):
        raise ValueError('invalid grid')
    x,y=(uv//stride).T
    H,W=(h+stride-1)//stride,(w+stride-1)//stride
    idx=np.full((H,W),-1,np.int32);idx[y,x]=np.arange(len(p),dtype=np.int32)
    if (idx>=0).sum()!=len(p):raise ValueError('duplicate grid support')
    # Mark BOTH ends of missing/long edges. Erode the complete square, not
    # only the subsampled fit stencil: cannot leap over holes at coarse radii.
    good=idx>=0
    for a,b in [(np.s_[:,:-1],np.s_[:,1:]),(np.s_[:-1,:],np.s_[1:,:])]:
        i,j=idx[a],idx[b]; ok=(i>=0)&(j>=0)
        ii,jj=i[ok],j[ok]; delta=p[ii].astype(float)-p[jj]
        length=np.linalg.norm(delta,axis=1)
        ok[ok]=(length>1e-10)&(length<.035*np.minimum(p[ii,2],p[jj,2]))
        good[a]&=ok;good[b]&=ok
    # Explicit zero border, including the all-valid-grid case.
    safe=distance_transform_cdt(np.pad(good,1,constant_values=False),metric='chessboard')[1:-1,1:-1]
    normal=n.copy();quats=q.copy();chosen=np.zeros(len(p),np.uint8)
    previous=n.astype(np.float64).copy()
    fitted=np.zeros(len(p),bool); counts={}
    def fit_plane(a):
        weights=np.ones(a.shape[:2],np.float64)
        for _ in range(3):
            center=np.sum(a*weights[...,None],axis=1)/weights.sum(1)[:,None]
            d=a-center[:,None,:]
            cov=np.einsum('bni,bn,bnj->bij',d,weights,d)/weights.sum(1)[:,None,None]
            values,vectors=np.linalg.eigh(cov)
            normal=vectors[:,:,0]
            residual=np.abs(np.einsum('bni,bi->bn',d,normal))
            sigma=np.maximum(1.4826*np.median(residual,axis=1),1e-5)
            weights=np.minimum(1.,1.5*sigma[:,None]/np.maximum(residual,1e-12))
        return normal,center,values
    for radius in radii:
        step=max(1,radius//2)
        offsets=np.array([(dx,dy) for dy in range(-radius,radius+1,step)
                          for dx in range(-radius,radius+1,step) if dx or dy])
        # Axis/cardinal neighbors fit at r=1, diagonals check; larger windows
        # alternate the stencil. The center is never a fit sample.
        train=((offsets//step).sum(1)%2)==(1 if radius==1 else 0)
        check=~train
        eligible=safe[y,x]>radius
        if radius!=radii[0]:eligible &= fitted
        ids=np.flatnonzero(eligible)
        counts[str(radius)]=dict(eligible=int(len(ids)),accepted=0)
        for start in range(0,len(ids),batch):
            i=ids[start:start+batch]
            neighbors=idx[y[i,None]+offsets[None,:,1],x[i,None]+offsets[None,:,0]]
            a=p[neighbors].astype(np.float64)-p[i,None,:]
            extent=np.median(np.linalg.norm(a,axis=2),axis=1)
            valid=extent>1e-10
            a/=np.maximum(extent[:,None,None],1e-10)
            candidate,center,e=fit_plane(a[:,train])
            base=n[i].astype(float)
            candidate*=np.where(np.sum(candidate*base,axis=1)<0,-1.,1.)[:,None]
            # Test on withheld offsets, with independent intercept for each
            # orientation estimated ONLY on the fit set.
            def error(direction):
                bias=np.median(np.einsum('bni,bi->bn',a[:,train],direction),axis=1)
                return np.abs(np.einsum('bni,bi->bn',a[:,check],direction)-bias[:,None])
            residual=error(candidate);baseline=error(base)
            score=np.quantile(residual,.75,axis=1);old=np.quantile(baseline,.75,axis=1)
            dot=np.sum(candidate*base,axis=1)
            prevdot=np.sum(candidate*previous[i],axis=1)
            # Planarity and cross-scale agreement prevent arbitrary wide fits
            # across sharp bends. Reject even an improving fit if evidence is
            # insufficient. No claim that these heuristic gates detect all folds.
            planar=(e[:,1]>1e-5)&(e[:,0]<=.06*e[:,1])
            accept=(valid&planar&(score<=plane_limit)&(residual.max(1)<=2.5*plane_limit)
                    &(score+1e-5<.95*old)&(dot>=np.cos(np.deg2rad(max_turn_deg)))
                    &((~fitted[i])|(prevdot>=np.cos(np.deg2rad(scale_turn_deg)))))
            # Do not expand through a scale that failed planarity/check support.
            if radius!=radii[0]:accept &= fitted[i]
            selected=i[accept];chosen[selected]=radius;normal[selected]=candidate[accept]
            previous[i]=candidate
            fitted[i]=valid&planar&(score<=plane_limit)&(residual.max(1)<=2.5*plane_limit)&(dot>=np.cos(np.deg2rad(max_turn_deg)))&((~fitted[i])|(prevdot>=np.cos(np.deg2rad(scale_turn_deg))))
            counts[str(radius)]['accepted']+=int(accept.sum())
    changed=np.flatnonzero(chosen)
    for start in range(0,len(changed),batch):
        i=changed[start:start+batch]
        old=Rotation.from_quat(q[i][:,[1,2,3,0]])
        current=old.as_matrix()[:,:,2]
        target=normal[i].astype(float)
        target*=np.where(np.sum(current*target,axis=1)<0,-1.,1.)[:,None]
        axis=np.cross(current,target); length=np.linalg.norm(axis,axis=1)
        angle=np.arctan2(length,np.sum(current*target,axis=1))
        vec=axis*(angle/np.maximum(length,1e-15))[:,None]
        new=(Rotation.from_rotvec(vec)*old).as_quat()[:,[3,0,1,2]]
        new*=np.where(np.sum(new*q[i],axis=1)<0,-1.,1.)[:,None]
        quats[i]=new
    result=dict(data,normal=normal,quats=quats)
    report=dict(method='native_xyz_robust_pca_v1',rows=len(p),changed_rows=len(changed),
                selected_radius_histogram={str(r):int((chosen==r).sum()) for r in (0,*radii)},
                scales=counts,centers_unchanged=True,eigenvalues_unchanged=True,
                support_unchanged=True,colors_opacities_unchanged=True,
                radius_units='sampled export-grid pixels (multiply by stride)',
                independent_view_validated=False,metric_validated=False,geometry_published=False,
                F_ready=False)
    return result,chosen,report

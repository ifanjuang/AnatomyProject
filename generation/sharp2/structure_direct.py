"""Directional surface sampling proposals; never modify a sealed SHARP reference.
Independent RGB and geometry evidence, rectangular tangent footprints, explicit
family budget, deterministic selection. Local proxy is not a render objective.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from direct_anatomy import build,valid_depth
from camera_contract import intrinsics,projection_jacobian
from enhanced_ply import to_linear

CONFIGS=((2,1),(1,2),(2,2))


def _rectangular_footprints(d,K,width,height,sigma=.65,thickness=.12):
    p=d['means'].astype(np.float64); n=d['normal'].astype(np.float64); inv=np.linalg.inv(K)
    z=p[:,2]; ray=p/z[:,None]; den=(ray*n).sum(1)
    D=z[:,None,None]*(inv[None,:,:2]-ray[:,:,None]*(n@inv[:,:2])[:,None,:]/den[:,None,None])
    # Clamp grazing amplification before rectangular scaling, as in direct_anatomy.build.
    U,S,V=np.linalg.svd(D,full_matrices=False)
    D=(U*np.minimum(S,3*z[:,None]/min(K[0,0],K[1,1]))[:,None,:])@V
    U,S,_=np.linalg.svd(D*np.asarray([width,height])[None,None,:],full_matrices=False)
    R=np.concatenate((U,np.cross(U[:,:,0],U[:,:,1])[:,:,None]),axis=2)
    d['quats']=Rotation.from_matrix(R).as_quat()[:,[3,0,1,2]].astype(np.float32)
    S*=sigma; d['scales']=np.column_stack((S,thickness*S[:,1])).astype(np.float32)


def _projected(d,ids,K):
    R=Rotation.from_quat(d['quats'][ids][:,[1,2,3,0]]).as_matrix()
    A=projection_jacobian(d['means'][ids],K)@(R[:,:,:2]*d['scales'][ids,None,:2])
    return A@A.transpose(0,2,1)


def refine_structure(base,z,alpha,rgb,K,*,stride,max_points=2_000_000,support=None,normals=None,
                     color_threshold=.06,geometry_threshold=.06,jump=.035,subject_guard=None):
    if type(stride)!=int or stride not in (2,4,8,16) or type(max_points)!=int or max_points<1 or not 0<color_threshold<=1 or not 0<geometry_threshold<=1 or not 0<jump<=.1:raise ValueError('invalid structure policy')
    z=np.asarray(z); alpha=np.asarray(alpha); rgb=np.asarray(rgb); K=intrinsics(K);valid=valid_depth(z,alpha)
    if rgb.shape!=(*z.shape,3) or rgb.dtype!=np.uint8:raise ValueError('aligned uint8 RGB required')
    if support is not None:
        support=np.asarray(support)
        if support.shape!=z.shape or support.dtype!=bool:raise ValueError('invalid support')
        valid &= support
    uv=base['uv'];n=len(uv);h,w=z.shape
    if not n or n>max_points or uv.shape!=(n,2) or not np.issubdtype(uv.dtype,np.integer) or (uv<0).any() or (uv[:,0]>=w).any() or (uv[:,1]>=h).any() or (uv%stride).any() or len(np.unique(uv,axis=0))!=n:raise ValueError('invalid coarse samples or budget')
    x,y=uv.T; proj=base['means']@K.T
    if not valid[y,x].all() or not np.allclose(proj[:,:2]/proj[:,2:],uv,atol=.002,rtol=0) or not np.allclose(base['means'][:,2],z[y,x],rtol=2e-6,atol=0) or not np.array_equal(base['rgb'],rgb[y,x]):raise ValueError('coarse reference does not match depth/RGB')
    inv=np.linalg.inv(K); safe=(x+stride<=w)&(y+stride<=h); step=stride//2
    if subject_guard is not None:
        if subject_guard.core.shape!=z.shape:raise ValueError("subject guard grid mismatch")
        safe &= subject_guard.safe(base,K)
    gain=np.zeros((n,3)); before=np.zeros((n,2))
    # Compare sampled approximation of the whole cell, not just corner contrast.
    # Texture cannot move any point: it may only justify additional observed samples.
    yy,xx=np.indices((stride,stride)); dx=xx.ravel();dy=yy.ravel()
    for i in range(0,n,2048):
        sl=slice(i,min(i+2048,n));xi=np.minimum(x[sl,None]+dx,w-1);yi=np.minimum(y[sl,None]+dy,h-1);zz=z[y[sl],x[sl]]
        depth=z[yi,xi]; good=valid[yi,xi]&(alpha[yi,xi]>=.95)&(np.abs(depth-zz[:,None])<=jump*zz[:,None]);
        if subject_guard is not None:good &= subject_guard.core[yi,xi]
        safe[sl]&=good.all(1)
        dep=np.where(good,depth,zz[:,None]); C=to_linear(rgb[yi,xi].astype(np.float32)/255)
        P=(np.stack((xi,yi,np.ones_like(xi)),axis=-1)@inv.T)*dep[...,None]
        # Signed distance in units of local projected cell width, scale invariant.
        G=((P-base['means'][sl,None,:])*base['normal'][sl,None,:]).sum(-1)/(zz[:,None]*stride/min(K[0,0],K[1,1]))
        ec=np.mean((C-C[:,:1])**2,axis=(1,2))/color_threshold**2; eg=np.mean(G**2,axis=1)/geometry_threshold**2
        before[sl]=np.column_stack((ec,eg))
        for j,(kx,ky) in enumerate(CONFIGS):
            sx=stride//kx;sy=stride//ky; idx=(dy//sy*sy)*stride+(dx//sx*sx)
            c=np.mean((C-C[:,idx])**2,axis=(1,2))/color_threshold**2
            g=np.mean((G-G[:,idx])**2,axis=1)/geometry_threshold**2
            # No proposal may worsen either proxy substantially, even if other improves.
            cg=ec-c; gg=eg-g
            gain[sl,j]=np.where((cg>=-.02)&(gg>=-.02),np.maximum(cg,0)+np.maximum(gg,0),0)
    gain[~safe]=0
    # Prioritize actual improvement, not compactness. Prefer cheaper only within 1% of best.
    eligible=(before.max(1)>=1)&safe;gain[~eligible]=0
    keep=np.ones(n,bool);used=0; selected=[]
    best=gain.max(1); order=np.flatnonzero(best>=.05);order=order[np.argsort(-best[order],kind='stable')]
    for idx in order:
        opts=sorted(range(3),key=lambda j:(-gain[idx,j],CONFIGS[j][0]*CONFIGS[j][1],j))
        top=opts[0]; near=[j for j in opts if gain[idx,j]>=.99*gain[idx,top]]
        opts=sorted(near,key=lambda j:(CONFIGS[j][0]*CONFIGS[j][1],-gain[idx,j],j))+[j for j in opts if j not in near]
        for j in opts:
            kx,ky=CONFIGS[j];cost=kx*ky-1
            if gain[idx,j]<.05 or n+used+cost>max_points:continue
            selected.append((idx,j));used+=cost;break
    report=dict(coarse_count=n,eligible_parents=int(len(order)),protected_cells=int((~safe).sum()),budget_selected=len(selected),replaced_parents=0,child_count=0,final_count=n,config_counts={'2x1':0,'1x2':0,'2x2':0},rejected_families=0,geometry_published=False,metric_validated=False,independent_view_validated=False,proxy='whole-cell linear RGB and signed tangent residual approximation; not a raster loss')
    pieces=[];parents=[];rects=[]
    for j,(kx,ky) in enumerate(CONFIGS):
        ids=np.asarray([idx for idx,jj in selected if j==jj],dtype=int)
        if not len(ids):continue
        offsets=np.array([(u*stride//kx,v*stride//ky) for v in range(ky) for u in range(kx)])
        count=len(offsets); coords=(uv[ids,None,:]+offsets).reshape(-1,2);mask=np.zeros(z.shape,bool);mask[coords[:,1],coords[:,0]]=True
        try:fine,_=build(z,alpha,rgb,K,normals=normals,support=mask,stride=step,max_points=max_points,jump=jump)
        except ValueError as exc:
            if str(exc)!='no supported tangent samples':raise
            report['rejected_families']+=len(ids);continue
        keys=fine['uv'][:,1].astype(np.int64)*w+fine['uv'][:,0]; ix=np.argsort(keys);keys=keys[ix];req=coords[:,1].astype(np.int64)*w+coords[:,0];pos=np.searchsorted(keys,req);found=pos<len(keys);pos=np.minimum(pos,len(keys)-1);found &= keys[pos]==req
        complete=found.reshape(-1,count).all(1);report['rejected_families']+=int((~complete).sum());ids=ids[complete];fi=ix[pos.reshape(-1,count)[complete]].ravel()
        if not len(ids):continue
        d={k:v[fi].copy() for k,v in fine.items()};_rectangular_footprints(d,K,stride//kx,stride//ky)
        # Never enlarge projected covariance appreciably. At least one direction
        # must shrink; thickness must shrink. This permits 1-axis refinement.
        B=_projected(base,ids,K);C=_projected(d,np.arange(len(fi)),K);vals,U=np.linalg.eigh(B); W=(U/np.sqrt(np.maximum(vals,1e-20))[:,None,:])@U.transpose(0,2,1);W=np.repeat(W,count,axis=0)
        ev=np.linalg.eigvalsh(W@C@W.transpose(0,2,1));thick=d['scales'][:,2]<=np.repeat(base['scales'][ids,2],count)*.85
        ok=((ev[:,1]<=1.05**2)&(ev[:,0]<=.8**2)&thick).reshape(-1,count).all(1)
        if subject_guard is not None:ok &= subject_guard.safe(d,K).reshape(-1,count).all(1)
        report['rejected_families']+=int((~ok).sum());ids=ids[ok];good=np.repeat(ok,count);d={k:v[good] for k,v in d.items()}
        if not len(ids):continue
        keep[ids]=False;pieces.append(d);parents.append(np.repeat(uv[ids],count,axis=0));rects.append(np.tile([stride//kx,stride//ky],(len(d['uv']),1)));report['config_counts'][f'{kx}x{ky}']=len(ids)
    out={k:np.concatenate([v[keep]]+[p[k] for p in pieces]) for k,v in base.items()}; children=len(out['uv'])-int(keep.sum())
    provenance=dict(parent_uv=np.concatenate([uv[keep]]+parents),level=np.concatenate([np.zeros(keep.sum(),np.uint8),np.ones(children,np.uint8)]),cell_hw_xy=np.concatenate([np.full((keep.sum(),2),stride,dtype=int)]+rects))
    report.update(replaced_parents=int((~keep).sum()),child_count=children,final_count=len(out['uv']),retained_parent_count=int(keep.sum()))
    return out,provenance,report


def regional_gate(base_folder,candidate_folder,base_views,candidate_views,rgb,alpha,**kwargs):
    """Existing render guard plus regional source protection (not view truth)."""
    from adaptive_direct import compare_renders
    from PIL import Image
    from pathlib import Path
    gate=compare_renders(base_folder,candidate_folder,base_views,candidate_views,rgb,alpha,**kwargs)
    if not gate['native_raster'] or not gate['source']:return gate
    def read(folder,views):
        v=next(x for x in views['views'] if x['yaw']==0)
        return to_linear(np.array(Image.open(Path(folder)/v['rgb'])).astype(np.float32)/255)
    t=to_linear(rgb.astype(np.float32)/255);e0=np.mean((read(base_folder,base_views)-t)**2,axis=2);e1=np.mean((read(candidate_folder,candidate_views)-t)**2,axis=2);h,w=alpha.shape
    # Two scales, relative to image size. Ignore almost-empty cells.
    tested=0;regressed=0;worst=0.
    for bins in (8,16):
        for ys in np.array_split(np.arange(h),min(h,bins)):
            for xs in np.array_split(np.arange(w),min(w,bins)):
                sl=np.ix_(ys,xs);m=alpha[sl]>=.98
                if m.sum()<max(4,m.size*.5):continue
                a=float(e0[sl][m].mean());b=float(e1[sl][m].mean());delta=b-a;tested+=1;worst=max(worst,delta)
                if delta>max(.002,.10*a):regressed+=1
    gate['regional_source']=dict(tested_tiles=tested,regressed_tiles=regressed,worst_absolute_mse_increase=worst,max_absolute_floor=.002,max_relative_increase=.10)
    if regressed or not tested:gate['status']='diagnostic_gate_not_passed'
    return gate

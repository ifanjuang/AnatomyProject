"""Read-only visual diagnostic: SHARP and measured-grid surface hypotheses.
V3.2: native orthographic projection, robust common DP2 subject framing across checkpoints.
V2 support, footprint and provenance checks are retained.
No inference, no source modification, no canonical binding, no metric validation.
Uses Sharp2's existing renderer and audited native PLY reader. Surface previews
are thin Gaussian surfels at actual XYZ samples, not transported SHARP GS.
"""
import argparse, hashlib, json, math, re, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial.transform import Rotation


def require(ok, msg):
    if not ok: raise ValueError(msg)


def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def digest(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def rays(K, hw):
    y,x=np.indices(hw,dtype=np.float32)
    return np.stack((x,y,np.ones_like(x)),axis=-1)@np.linalg.inv(K).astype(np.float32).T


def surfels(points, alpha, rgb, common, stride=2, *, K=None):
    """Use actual XYZ, no projection override. Local finite differences; no bridges
    across rejected neighbors. Reject degenerate and long edges. No hole filling."""
    p=np.asarray(points,np.float32)[::stride,::stride]
    a=np.asarray(alpha,np.float32)[::stride,::stride]
    c=rgb[::stride,::stride]; good=common[::stride,::stride].copy()
    require(p.shape[:2]==a.shape==good.shape and p.shape[-1]==3,'surface grid mismatch')
    good &= np.isfinite(p).all(-1)&(p[...,2]>0)
    y,x=np.nonzero(good); z=p[y,x]; valid=np.ones(len(x),bool); dirs=[]
    require(len(z)>0,'no valid surface points')
    # Independent screen-space sampling scale, not a global scene median.
    if K is not None:
        K=np.asarray(K,float); require(K.shape==(3,3) and np.isfinite(K).all() and min(K[0,0],K[1,1])>0,'invalid footprint camera')
        pixel=z[:,2]*stride/min(K[0,0],K[1,1])
    else: pixel=None
    for dx,dy in [(1,0),(0,1)]:
        vec=np.zeros_like(z); count=np.zeros(len(x),np.int32)
        for sign in (-1,1):
            yy=np.clip(y+sign*dy,0,p.shape[0]-1);xx=np.clip(x+sign*dx,0,p.shape[1]-1)
            delta=(p[yy,xx]-z)*sign; length=np.linalg.norm(delta,axis=1)
            ok=good[yy,xx]&((yy!=y)|(xx!=x))&np.isfinite(delta).all(1)&(length>1e-10)&(length<.035*z[:,2])
            if pixel is not None: ok &= length < 8*pixel
            vec+=np.where(ok[:,None],delta,0);count+=ok
        dirs.append(vec/np.maximum(count,1)[:,None]);valid &= count>0
    D=np.stack(dirs,axis=-1); ids=np.flatnonzero(valid)
    require(len(ids)>0,'no valid tangent neighbors')
    U,S,_=np.linalg.svd(D[ids],full_matrices=False)
    ok=(S[:,1]>1e-9)&(S[:,0]/np.maximum(S[:,1],1e-12)<30)
    # Reject long tangent edges compared with the typical local sampling scale.
    typical=float(np.median(S[ok,0])) if ok.any() else 0.
    if pixel is None: ok &= S[:,0]<8*typical
    ids=ids[ok];U=U[ok];S=S[ok];require(len(ids)>0,'no nondegenerate tangents')
    n=np.cross(U[:,:,0],U[:,:,1]);R=np.concatenate((U,n[:,:,None]),axis=2)
    q=Rotation.from_matrix(R).as_quat()[:,[3,0,1,2]]
    if pixel is None: sc=np.column_stack((.65*S,.078*S[:,1]))
    else:
        # Keep centers and tangent orientation. Limit visual stretching, not geometry.
        major=np.minimum(.65*S[:,0],2.0*pixel[ids]); minor=np.minimum(.65*S[:,1],major)
        major=np.minimum(major,4*minor)
        sc=np.column_stack((major,minor,.12*minor))
    yy,xx=y[ids],x[ids]
    return {k:np.asarray(v,dtype=np.uint8 if k=='rgb' else np.int32 if k=='uv' else np.float32) for k,v in dict(means=z[ids],quats=q,scales=sc,opacities=.98*a[yy,xx],rgb=c[yy,xx],normal=n,uv=np.stack((xx*stride,yy*stride),1)).items()}


def common_rows(ds, hw):
    """Same admitted UV samples for all surface variants; no native GS filtering."""
    masks=[]
    for d in ds:
        m=np.zeros(hw,bool);u,v=d['uv'].T;m[v,u]=True;masks.append(m)
    mask=np.logical_and.reduce(masks);require(mask.any(),'empty common tangent support')
    return [{k:v[mask[d['uv'][:,1],d['uv'][:,0]]] for k,v in d.items()} for d in ds]


def normal_agreement(ds, normals, hw):
    """Equal admitted UV support. Sign-invariant plane angle; no axis fitting."""
    matched=common_rows(ds,hw)
    u,v=matched[0]['uv'].T; ext=normals[v,u]
    valid=np.isfinite(ext).all(1)&(np.abs(np.linalg.norm(ext,axis=1)-1)<.05)
    require(valid.any(),'no common valid normal observations')
    report={}
    for name,d in zip(('B0_raw','B1_rigid','B2_ray','D0_dp2'),matched):
        dot=np.sum(d['normal'][valid]*ext[valid],axis=1).clip(-1,1)
        angle=np.degrees(np.arccos(np.abs(dot)))
        report[name]=dict(samples=int(valid.sum()),median_deg=float(np.median(angle)),p95_deg=float(np.percentile(angle,95)),within_30deg=float(np.mean(angle<=30)))
    return dict(common_samples=int(valid.sum()),variants=report,axis_hypothesis_only=True,metric_validated=False)


def edge_change(p,q,mask,stride):
    """Local edge length change B1->B2, after same scale. Only short valid edges."""
    p=p[::stride,::stride];q=q[::stride,::stride];mask=mask[::stride,::stride]
    vals=[]
    for a,b in ((np.s_[:,:-1],np.s_[:,1:]),(np.s_[:-1,:],np.s_[1:,:])):
        x=np.linalg.norm(p[b]-p[a],axis=-1);y=np.linalg.norm(q[b]-q[a],axis=-1)
        valid=mask[a]&mask[b]&np.isfinite(x)&np.isfinite(y)&(x>1e-9)&(y>1e-9)&(x<.035*np.minimum(p[a][...,2],p[b][...,2]))
        vals.append(np.abs(np.log(y[valid]/x[valid])))
    v=np.concatenate(vals)
    return dict(edges=len(v),median_abs_log_length_ratio=float(np.median(v)) if len(v) else None,p95_abs_log_length_ratio=float(np.percentile(v,95)) if len(v) else None,fraction_over_10pct_symmetric=float(np.mean(v>np.log(1.1))) if len(v) else None)


def load_gs(path,f,hw):
    from enhanced_ply import inspect
    from ply_audit import audit,columns
    v,_=inspect(path,f,hw[1],hw[0],mmap=False)
    require(audit(path,mmap=False)['status']=='passed','invalid Gaussian PLY')
    c=.5+.28209479177387814*columns(v,('f_dc_0','f_dc_1','f_dc_2'))
    require(np.isfinite(c).all() and (c>=-1e-6).all() and (c<=1+1e-6).all(),'invalid PLY DC color')
    from scipy.special import expit
    return dict(means=columns(v,('x','y','z')),scales=np.exp(columns(v,('scale_0','scale_1','scale_2'))),quats=columns(v,('rot_0','rot_1','rot_2','rot_3')),opacities=expit(v['opacity']),srgb=c.clip(0,1).astype(np.float32))


def scale_native(d, grid, f, hw, prior, alpha):
    import torch
    from native_spatial import moments
    from raster_backend import RasterBackend
    t=lambda a:torch.as_tensor(np.ascontiguousarray(a),device='cuda',dtype=torch.float32)
    r=moments(*[t(d[k]) for k in ('means','quats','scales','opacities')],grid,f,hw,RasterBackend())
    z=r['depth'].cpu().numpy();support=r['support'].cpu().numpy()
    # Nearest sampling of HD depth and mask at source raster centers.
    h,w=prior.shape;yy=np.minimum(h-1,np.floor((np.arange(hw[0])+.5)*h/hw[0]).astype(int));xx=np.minimum(w-1,np.floor((np.arange(hw[1])+.5)*w/hw[1]).astype(int))
    dp=prior[np.ix_(yy,xx)];a=alpha[np.ix_(yy,xx)]
    valid=support&(a>.8)&np.isfinite(dp)&(dp>0)&np.isfinite(z)&(z>0)
    require(valid.sum()>=128,'insufficient native foreground support for scale-only comparison')
    s=float(np.exp(np.median(np.log(dp[valid])-np.log(z[valid]))));require(np.isfinite(s) and s>0,'invalid uniform scale')
    return s,int(valid.sum())


def sheet(path, photo, variants, angle, mode='rgb'):
    # Uncropped, equal-size images; no per-variant automatic zoom.
    ims=[]
    if photo is not None and angle==0 and mode=='rgb':ims.append(('Photo source',photo))
    for label,folder in variants:
        with Image.open(folder/f'yaw_{angle:+03d}_{mode}.png') as f:ims.append((label,f.convert('RGB')))
    w,h=ims[-1][1].size; cols=min(3,len(ims)); rows=math.ceil(len(ims)/cols); gap=8; head=48
    canvas=Image.new('RGB',(cols*(w+gap)+gap,rows*(h+head+gap)+gap),(27,27,27));draw=ImageDraw.Draw(canvas)
    for i,(label,im) in enumerate(ims):
        x=gap+(i%cols)*(w+gap);y=gap+(i//cols)*(h+head+gap)
        lines=[]; line=''
        for word in label.split():
            candidate=(line+' '+word).strip()
            if line and draw.textlength(candidate)>w-8:lines.append(line);line=word
            else:line=candidate
        lines.append(line)
        draw.multiline_text((x+4,y+4),'\n'.join(lines[:3]),fill='white',spacing=1);canvas.paste(im.resize((w,h),Image.Resampling.LANCZOS),(x,y+head))
    canvas.save(path)


def ortho_rotation(angle):
    a=math.radians(angle); c,s=math.cos(a),math.sin(a)
    return np.array([[c,0,s],[0,1,0],[-s,0,c]],np.float64)


def ortho_frame(dp, mask, hw, max_pixels, angles):
    """Robust subject-only framing from the same sealed DP2 and mask for all models.
    Trim depth outliers ONLY when choosing a camera; never filter rendered data.
    Use robust bounds, a common pivot, and one pixels-per-unit scale at all angles.
    """
    points=np.asarray(dp)[mask].astype(np.float64)
    require(len(points)>128 and np.isfinite(points).all() and (points[:,2]>0).all(),'invalid orthographic reference')
    # The original max-based bounds could be dominated by a single far-away
    # point (e.g. background leakage in matting). Use a robust depth fence.
    q1,med,q3=np.quantile(points[:,2],[.25,.5,.75])
    iqr=q3-q1
    # Minimum tolerance keeps near-planar subjects and small real relief intact.
    pad=max(3.*iqr,.05*med)
    low=max(0.,q1-pad); high=q3+pad
    inlier=(points[:,2]>=low)&(points[:,2]<=high)
    require(int(inlier.sum())>128,'insufficient robust DP2 framing support')
    ref=points[inlier]
    # Small tails on XYZ are ignored for framing only; margins cover normal
    # extremities. A full reference/render remains available in the source files.
    lo,hi=np.quantile(ref,[.005,.995],axis=0)
    center=(lo+hi)*.5; half=(hi-lo)*.5
    h,w=hw; factor=min(1.,math.sqrt(max_pixels/(h*w)))
    hh,ww=max(1,int(h*factor)),max(1,int(w*factor))
    # Bounding box corners projected on every yaw; no per-angle or model zoom.
    half_x=max(float(np.abs(ortho_rotation(a)[0])@half) for a in angles)
    half_y=float(half[1]); extent=max(2*half_x/ww,2*half_y/hh)
    require(np.isfinite(extent) and extent>0,'degenerate orthographic frame')
    margin=1.20; ppu=1/(margin*extent)
    return dict(center=center.tolist(),pixels_per_reference_unit=float(ppu),grid_hw=[hh,ww],
                margin_factor=margin,reference='DP2 foreground, robust depth fence and 0.5/99.5 percentile XYZ bounds; fixed across model runs',
                reference_bounds_xyz=[lo.tolist(),hi.tolist()],reference_half_extent_xyz=half.tolist(),
                framing_samples=int(len(points)),framing_depth_inliers=int(len(ref)),
                framing_depth_excluded=int(len(points)-len(ref)),framing_depth_fence=[float(low),float(high)],
                full_bounds_xyz=[points.min(0).tolist(),points.max(0).tolist()],
                reference_fill_y=float(2*half_y*ppu/hh),reference_max_fill_x=float(2*half_x*ppu/ww),
                framing_only=True,angles=list(angles),metric_validated=False)


def ortho_view(means,frame,angle,display_scale=1.,display_offset=(0.,0.,0.)):
    """Map source coordinates to common display units through camera only.
    Uniform scale affects K, never the source points or covariances."""
    require(np.isfinite(display_scale) and display_scale>0,'invalid display scale')
    R=ortho_rotation(angle);center=(np.asarray(frame['center'])-np.asarray(display_offset))/display_scale
    h,w=frame['grid_hw']; ppu=frame['pixels_per_reference_unit']*display_scale
    # Position the camera from the reference subject, not a far-away scene GS.
    # For ortho, moving along view Z changes neither XY nor projected scale.
    # Background outside the camera's near/far range may be clipped; data untouched.
    half=np.asarray(frame['reference_half_extent_xyz'],dtype=np.float64)
    radius=max(float(np.linalg.norm(half)),1e-6)
    distance=4.*radius/display_scale
    V=np.eye(4); V[:3,:3]=R; V[:3,3]=-R@center; V[2,3]+=distance
    K=np.array([[ppu,0,w/2],[0,ppu,h/2],[0,0,1]],np.float64)
    return V,K


def render_ortho(data,frame,folder,*,display_scale=1.,display_offset=(0.,0.,0.),backend=None,device='cuda'):
    import torch
    from raster_backend import RasterBackend
    from enhanced_ply import to_linear,to_srgb
    backend=RasterBackend() if backend is None else backend
    require('camera_model' in backend.parameters,'gsplat backend lacks explicit orthographic camera support')
    t=lambda a:torch.as_tensor(np.ascontiguousarray(a),device=device,dtype=torch.float32)
    p,q,sc,o,c=map(t,(data['means'],data['quats'],data['scales'],data['opacities'],
                       to_linear(data['srgb'] if 'srgb' in data else data['rgb'].astype(np.float32)/255)))
    hh,ww=frame['grid_hw'];rows=[]
    with torch.no_grad():
        for angle in frame['angles']:
            V,K=ortho_view(data['means'],frame,angle,display_scale,display_offset)
            view=t(V); k=t(K)
            opts=dict(camera_model='ortho',render_mode='RGB',near_plane=1e-6,rasterize_mode='classic',packed=True)
            rgb,a,_=backend(p,q,sc,o,c,view[None],k[None],ww,hh,**opts)
            shade=torch.full_like(c,.35)
            if 'normal' in data:
                normal=t(data['normal'])@view[:3,:3].T
                light=t([-.4,-.5,1.]);light=light/light.norm()
                shade=(.12+.60*(normal@light).abs().clamp(0,1))[:,None].expand_as(c).contiguous()
            gray,aa,_=backend(p,q,sc,o,shade,view[None],k[None],ww,hh,**opts)
            require(bool(torch.isfinite(rgb).all()&torch.isfinite(gray).all()&torch.isfinite(a).all()) and torch.allclose(a,aa,atol=2e-4,rtol=2e-3),'invalid orthographic raster')
            tag=f'yaw_{angle:+03d}';alpha=a[0,...,0].cpu().numpy().clip(0,1)
            def save(x,name):Image.fromarray(np.rint(to_srgb(x[0].cpu().numpy().clip(0,1))*255).astype(np.uint8)).save(folder/f'{tag}_{name}.png')
            save(rgb,'rgb');save(gray,'gray');Image.fromarray(np.rint(alpha*255).astype(np.uint8)).save(folder/f'{tag}_alpha.png')
            # Centers outside the common frame, not a measure of anatomical coverage.
            # Chunked CPU check avoids allocating another full scene.
            outside=0; behind=0
            for start in range(0,len(data['means']),200000):
                pts=np.asarray(data['means'][start:start+200000],np.float64)
                xy=(pts@V[:2,:3].T+V[:2,3]) * K[0,0]+K[:2,2]
                outside+=int(((xy[:,0]<0)|(xy[:,0]>=ww)|(xy[:,1]<0)|(xy[:,1]>=hh)).sum())
                behind+=int(((pts@V[2,:3]+V[2,3])<=1e-6).sum())
            iy,ix=np.nonzero(alpha>.5)
            bbox=[int(ix.min()),int(iy.min()),int(ix.max())+1,int(iy.max())+1] if len(ix) else None
            rows.append(dict(yaw=angle,K=K.tolist(),view=V.tolist(),centers_outside_frame=outside,
                             centers_behind_near_plane=behind,alpha_bbox_xyxy=bbox,
                             alpha_bbox_fill_y=float((bbox[3]-bbox[1])/hh) if bbox else 0.,
                             alpha_gt_half_pixels=int((alpha>.5).sum()),alpha_gt_90_pixels=int((alpha>.9).sum()),
                             rgb=f'{tag}_rgb.png',gray=f'{tag}_gray.png',alpha=f'{tag}_alpha.png'))
    return dict(camera_model='ortho',gray_mode='normal_lighting_proxy' if 'normal' in data else 'constant_unlit_gray',
                backend=backend.version,grid_hw=[hh,ww],display_scale=float(display_scale),display_offset=np.asarray(display_offset,dtype=np.float64).tolist(),views=rows,independent_view_validated=False)


def run(args):
    repo=Path(args.repo).resolve(strict=True);sys.path.insert(0,str(repo))
    import torch
    from hd_context import load
    from native_reference import verify
    from metric_artifacts import atomic_manifest
    from direct_anatomy import export
    from camera_contract import resize_crop
    from source_adapters import sapiens_input_contract
    from prepare_9e_binding import sealed_npz
    require(torch.cuda.is_available(),'existing CUDA worker required')
    paths=[Path(getattr(args,k)).resolve(strict=True) for k in ('point_report','dp2_report','alignment_report')]
    pr,dr,ar=map(read,paths); hashes=[digest(p) for p in paths]
    normal_path=Path(args.normal_report).resolve(strict=True) if args.normal_report else None
    normals_report=read(normal_path) if normal_path else None
    normal_hash=digest(normal_path) if normal_path else None
    if normals_report: require(normals_report['schema']=='sharp2.9e.evidence_batch/1' and normals_report['stage']=='normals' and normals_report['execute'] is True,'executed normals report required')
    require(pr['schema']=='sharp2.9e.pointmap_batch/1' and dr['schema']=='sharp2.9e.evidence_batch/1' and dr['stage']=='dp2' and ar['schema']=='sharp2.9e.pointmap_align_diagnostic/1','unexpected report type')
    require(ar['pointmap_report_sha256']==hashes[0] and ar['dp2_report_sha256']==hashes[1],'alignment reports do not match inputs')
    selected=args.case or list(ar['cases']);require(len(set(selected))==len(selected) and all(k in ar['cases'] and k in dr['cases'] and k in pr['cases'] and re.fullmatch(r'[A-Za-z0-9_]+:[A-Za-z0-9_]+',k) for k in selected),'invalid cases')
    out=Path(args.output).resolve(); protected=[repo,*[p.parent for p in paths]]
    if normal_path: protected.append(normal_path.parent)
    for k in selected:
        ctx=Path(pr['cases'][k]['context']).resolve();protected.extend([ctx,Path(read(ctx/'context.json')['job']).resolve(),Path(pr['cases'][k]['artifact']).resolve().parent,Path(dr['cases'][k]['artifact']).resolve().parent])
    require(not out.exists() and not any(out.is_relative_to(p) for p in protected),'fresh output outside inputs required')
    out.mkdir(parents=True);result=dict(schema='sharp2.9e.visual_compare/2',status='running',comparator_version='3.2-robust-frame',input_reports={str(p):h for p,h in zip(paths,hashes)},cases={},metric_validated=False,F_ready=False,geometry_published=False,independent_view_validated=False)
    if normal_path: result['input_reports'][str(normal_path)]=normal_hash
    for key in selected:
        print('Case:',key,flush=True)
        row={};result['cases'][key]=row
        try:
            v,e,b=pr['cases'][key],dr['cases'][key],ar['cases'][key]
            require(v['returncode']==e['returncode']==0 and b['status']=='diagnostic_complete','missing successful evidence')
            ctx=Path(v['context']).resolve();r,image,K=load(ctx);ch=digest(ctx/'context.json');ih=digest(image);hw=tuple(r['target_hw'])
            require(Path(e['context']).resolve()==ctx and ch==v['context_sha256']==e['report']['context_sha256'] and ih==e['report']['rgb_sha256'] and np.allclose(K,b['K_unchanged'],rtol=0,atol=1e-8),'context mismatch')
            raw,dep=map(lambda x:Path(x).resolve(strict=True),(v['artifact'],e['artifact']));rh,dh=digest(raw),digest(dep)
            require(rh==v['artifact_sha256']==b['pointmap_sha256'] and dh==e['artifact_sha256']==b['dp2_sha256'],'artifact changed')
            dpath,drep=sealed_npz(dep.parent,'sharp2.hd_evidence/1','dp2');require(dpath==dep and drep==e['report'],'DP2 seal mismatch')
            with np.load(raw,allow_pickle=False) as a,np.load(dep,allow_pickle=False) as d:
                require(str(a['image_sha256'].item())==ih and str(a['mask_sha256'].item())==v['mask_sha256'] and str(a['model_id'].item())==pr['model'] and str(a['model_revision'].item())==pr['revision'],'pointmap provenance mismatch')
                require(np.array_equal(a['axes'],pr['axes_hypothesis']) and np.array_equal(a['rgb_to_map'],[[1,0,0],[0,1,0]]),'unexpected pointmap axes or grid')
                s,contract=sapiens_input_contract(a);require(s==1 and contract['pointmap_stage']=='metric_postprocessed','unexpected pointmap scale')
                require(str(d['context_sha256'].item())==ch and str(d['image_sha256'].item())==ih and np.allclose(d['reference_intrinsics'],K,rtol=0,atol=1e-8),'DP2 camera mismatch')
                p=(a['points']@a['axes'].T).astype(np.float32);alpha=a['alpha'].astype(np.float32);z=d['depth'].astype(np.float32)
            require(p.shape==(*hw,3) and alpha.shape==z.shape==hw and np.isfinite(alpha).all() and ((alpha>=0)&(alpha<=1)).all(),'invalid raster')
            with Image.open(image) as f:photo=f.convert('RGB');rgb=np.asarray(photo)
            translation=np.asarray(b['translated']['translation_xyz_model_units'],np.float32); scale=float(b['translated']['dp2_relative_scale_fit_train'])
            require(np.isfinite(translation).all() and np.isfinite(scale) and scale>0,'invalid alignment')
            moved=(p+translation)*scale; ray=rays(K,hw)
            foreground=alpha>.8
            projected=ray*moved[...,2,None]; dp=ray*z[...,None]
            grids=(p,moved,projected,dp)
            masks=[foreground&np.isfinite(q).all(-1)&(q[...,2]>0) for q in grids]
            common=np.logical_and.reduce(masks); require(common.sum()>128,'insufficient common depth support')
            stride=max(1,int(math.ceil(math.sqrt(np.prod(hw)/args.max_samples))))
            pivot=float(np.median(z[common]));implicit=np.asarray(v['camera_report']['reprojection']['implicit_camera']['intrinsics'],float)
            names=('B0_raw','B1_rigid','B2_ray','D0_dp2')
            surfaces=[surfels(q,alpha,rgb,m,stride,K=k) for q,m,k in zip(grids,masks,(implicit,K,K,K))]
            shared=common_rows(surfaces,hw)
            diagnostics=dict(support={name:dict(valid_grid_pixels=int(m.sum()),retained_rows=len(surf['means']),common_rows=len(c['means'])) for name,m,surf,c in zip(names,masks,surfaces,shared)},ray_reprojection_edge_change=edge_change(moved,projected,masks[1]&masks[2],stride),support_policy='independent surface previews; common rows for metrics only',footprint_policy='max edge 8 local projected pixels, max tangential sigma 2 pixels, max tangential anisotropy 4; centers untouched')
            if normals_report:
                ne=normals_report['cases'][key]; require(ne['status']=='evidence_ready' and ne['returncode']==0 and Path(ne['context']).resolve()==ctx,'normal case mismatch')
                npth=Path(ne['artifact']).resolve(strict=True); nhash=digest(npth)
                np0,nrep=sealed_npz(npth.parent,'sharp2.hd_evidence/1','normals')
                require(np0==npth and nrep==ne['report'] and nhash==ne['artifact_sha256'] and nrep['context_sha256']==ch and nrep['rgb_sha256']==ih,'normal seal mismatch')
                from normal_input import load_aligned_normals
                with np.load(npth,allow_pickle=False) as nd:
                    require(str(nd['context_sha256'].item())==ch and np.allclose(nd['reference_intrinsics'],K,rtol=0,atol=1e-8),'normal camera mismatch')
                normals,_,normal_meta=load_aligned_normals(npth,image,hw)
                diagnostics['normal_agreement']=normal_agreement(surfaces,normals,hw)
                diagnostics['normal_provenance']=normal_meta
                require(digest(npth)==nhash,'normal artifact changed')
            job=Path(r['job']).resolve();frame=r['frame'];require(all(digest(x)==sha for x,sha in r['source_sha256'].items()),'sealed HD producer changed');nr=verify(job,frame);native=job/'native_reference'/f'{frame}.ply';grade=job/'PLY'/f'{frame}.ply'
            manifest=job/'metric_local.json';mm=read(manifest);require(len(mm['views'])==1 and digest(grade)==mm['views'][0]['sha256']['ply'],'grade seal mismatch')
            gs_hashes={str(x):digest(x) for x in (native,grade,manifest,job/'native_reference'/f'{frame}.json')}
            nh,nw=nr['image_hw'];f=nr['focal_px'];from camera_contract import intrinsics
            mapped_K=resize_crop(intrinsics(f,(nh,nw)),hw[1]/nw,hw[0]/nh)
            require(np.allclose(mapped_K[0],K[0],atol=1e-3,rtol=1e-6) and abs(mapped_K[1,1]/K[1,1]-1)<.002 and abs(mapped_K[1,2]-K[1,2])<1e-3,'native/HD camera mismatch')
            n=load_gs(native,f,(nh,nw));g=load_gs(grade,f,(nh,nw));uniform,count=scale_native(n,nr['grid_lhw'],f,(nh,nw),z,alpha)
            normalized={**n,'means':n['means']*uniform,'scales':n['scales']*uniform}
            base=out/key.replace(':','__');base.mkdir();angles=(0,-30,30,-60,60,-90,90) if args.wide else (0,-30,30,-90,90)
            frame_plan=ortho_frame(dp,masks[3],hw,args.max_pixels,angles)
            print('  Ortho frame: %.3f px/ref-unit, subject Y fill %.1f%%, excluded from framing %d/%d' % (frame_plan['pixels_per_reference_unit'],100*frame_plan['reference_fill_y'],frame_plan['framing_depth_excluded'],frame_plan['framing_samples']),flush=True)
            model_label=pr['model'].split('-')[-1].upper()+' '+str(pr.get('precision','unknown')).upper()
            variants=[('A0_native','A0 SHARP natif (echelle de camera adaptee)',n,K,pivot/uniform,False),('A1_uniform','A1 SHARP echelle uniforme',normalized,K,pivot,False),('A2_grade','A2 SHARP grade existant',g,K,pivot,False),('B1_rigid',f'B1 SAPIENS {model_label} XYZ + translation',surfaces[1],K,pivot,True),('B2_ray',f'B2 SAPIENS {model_label} Z reprojete (non ARAP)',surfaces[2],K,pivot,True),('D0_dp2','D0 DP2 Large surface',surfaces[3],K,pivot,True)]
            row.update(status='rendering',orthographic_frame=frame_plan,model_label=model_label,uniform_native_scale=uniform,uniform_support=count,pivot_z_dp2=pivot,shared_K=K.tolist(),surface_stride=stride,common_surface_rows=len(shared[0]['means']),surface_diagnostics=diagnostics,pointmap_translation=translation.tolist(),pointmap_scale=scale,source_hashes=gs_hashes,variants={})
            atomic_manifest(out/'visual-report.json',result)
            for name,label,data,k,piv,is_surface in variants+[('B0_raw',f'B0 SAPIENS {model_label} XYZ brut (cadrage commun)',surfaces[0],implicit,float(np.median(surfaces[0]['means'][:,2])),True)]:
                folder=base/name;folder.mkdir();print('  Render:',name,flush=True)
                if is_surface:export(folder/'surface.ply',data)
                ds=uniform if name=='A0_native' else scale if name=='B0_raw' else 1.
                offset=translation*scale if name=='B0_raw' else (0.,0.,0.)
                rr=render_ortho(data,frame_plan,folder,display_scale=ds,display_offset=offset)
                row['variants'][name]=dict(label=label,render=rr,role='surface_proxy' if is_surface else 'native_gaussian_render')
                atomic_manifest(out/'visual-report.json',result)
            shared=[(label,base/name) for name,label,*_ in variants]
            for angle in angles:
                sheet(base/f'compare_{angle:+03d}.png',None,shared,angle)
                sheet(base/f'surface_gray_{angle:+03d}.png',photo,shared[3:],angle,'gray')
                # Raw centers unchanged; B0 shares B1's similarity only through camera framing.
                sheet(base/f'raw_shape_{angle:+03d}.png',None,[(f'B0 {model_label} XYZ brut - ortho cadrage commun',base/'B0_raw')],angle)
                sheet(base/f'raw_gray_{angle:+03d}.png',None,[(f'B0 {model_label} XYZ brut - ortho cadrage commun',base/'B0_raw')],angle,'gray')
            require(digest(raw)==rh and digest(dep)==dh and digest(image)==ih and digest(ctx/'context.json')==ch and all(digest(x)==sha for x,sha in gs_hashes.items()),'source changed')
            row.update(status='diagnostic_complete',note='All views use orthographic camera and shared robust DP2-derived subject frame. Depth outliers are excluded from framing only; source arrays remain unchanged. Background can extend outside the frame or behind the camera. A0 and A1 have equal display scale by camera only. B0 uses B1 similarity in camera only; raw XYZ unchanged. B0 and B1 therefore have the same shape but may differ in surfel support/footprints. No photo overlay or physical camera claim. B0/B1/B2/D0 use independent tangent support and bounded footprints; equal support for normal metrics only. Not multilayer GS. No ARAP or anatomical validation.')
        except Exception as exc:
            row.update(status='blocked',error=f'{type(exc).__name__}: {exc}');print(row['error'],flush=True)
        atomic_manifest(out/'visual-report.json',result)
    require([digest(p) for p in paths]==hashes,'report changed')
    if normal_path: require(digest(normal_path)==normal_hash,'normal report changed')
    result['status']='complete' if all(r['status']=='diagnostic_complete' for r in result['cases'].values()) else 'partial_or_blocked';atomic_manifest(out/'visual-report.json',result)
    return 0 if result['status']=='complete' else 1


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('repo','point-report','dp2-report','alignment-report','output'):ap.add_argument('--'+k,required=True)
    ap.add_argument('--normal-report');ap.add_argument('--case',action='append');ap.add_argument('--max-pixels',type=int,default=800000);ap.add_argument('--max-samples',type=int,default=400000);ap.add_argument('--wide',action='store_true')
    args=ap.parse_args();require(1<=args.max_pixels<=4_000_000 and 1000<=args.max_samples<=2_000_000,'invalid preview budgets');raise SystemExit(run(args))

"""Opt-in single-view Direct GS topology pilot. Separate output, fixed camera.
Explicit Enhanced SHARP SH0 bridge. No SH>0 or automatic replacement of base PLY.
"""
import argparse
import json
import math
import uuid
from pathlib import Path
import numpy as np
import torch
from PIL import Image
from topology_moments import split,merge,compatible_pairs,orient_split_children
from transaction_core import Rule
from transaction_session import TransactionSession,RasterEvaluator
from transaction_runner import atomic_report
from gaussian_store import GaussianStore
from surface_evidence import surface_evidence
from refine_surface import reference
from refine_direct import RGB_FIELDS,rgb_from_sh,sh_from_rgb
from ply_audit import audit,columns
from metric_integrity import digest


def write_ply(path,state):
    GaussianStore.validate(state)
    path=Path(path); tmp=path.with_suffix('.partial')
    if path.exists():raise FileExistsError(path)
    names='x y z nx ny nz f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'.split()
    try:
        with tmp.open('xb') as f:
            f.write(('ply\nformat binary_little_endian 1.0\nelement vertex '+str(len(state['ids']))+'\n'+''.join('property float '+n+'\n' for n in names)+'end_header\n').encode())
            for i in range(0,len(state['ids']),65536):
                sl=slice(i,i+65536); a=np.zeros((len(state['ids'][sl]),17),dtype='<f4');a[:,:3]=state['means'][sl];a[:,6:9]=sh_from_rgb(state['colors'][sl]);o=state['opacities'][sl];a[:,9]=np.log(o)-np.log1p(-o);a[:,10:13]=np.log(state['scales'][sl]);a[:,13:]=state['quats'][sl];a.tofile(f)
        if audit(tmp)['status']!='passed':raise ValueError('topology PLY audit failed')
        tmp.rename(path)
    finally:tmp.unlink(missing_ok=True)


def transact(state, proposals, evaluator, operation, checkpoint_dir, *, budget, parent_comparator=None):
    """Use existing persistent topology transaction. Each trial is isolated.
    Independent trial batches prevent a bad proposal from contaminating the base.
    """
    if operation not in ('split','merge'):raise ValueError('invalid operation')
    # Split requires genuine RGB improvement; merge permits tiny RGB loss to
    # reduce count. Both have strict shared depth and coverage guards.
    rules={k:Rule('min',v,v) for k,v in dict(mse=0. if operation=='split' else .00001,mae=.0005,gradient_mae=.001,depth_fixed_log_error=.001,gaussian_count=budget if operation=='split' else 0).items()}
    session=TransactionSession(state,evaluator,rules,checkpoint_dir=checkpoint_dir,coverage_tolerance=.002,tile_mse_tolerance=.0005,tile_depth_tolerance=.003)
    if not proposals:return session.snapshot(),dict(status='rollback',reason='no_admissible_proposals',attempts=[])
    objective='mse' if operation=='split' else 'gaussian_count'
    history=[];parent_preview=None
    if parent_comparator is not None:
        parent_preview=session.preview_attributes(**parent_comparator,objective='mse',min_gain=1e-8)
    for i,patch in enumerate(proposals):
        if callable(patch):patch=patch()
        # A failed proposal leaves revision zero; stop after the first success.
        gain=1e-8 if operation=='split' else 1.
        if 'add' in patch and parent_preview is not None and parent_preview['admissible']:
            gain=max(gain,parent_preview['gain']+1e-8)
        record=session.attempt_patch(lambda _:patch,objective=objective,min_gain=gain,strengths=(1.,))
        history.append(dict(index=i,status=record['status'],reasons=record['attempts'][-1]['reasons']))
        if record['status']=='accepted':return session.snapshot(),dict(record,selected_proposal=i,proposal_results=history,parent_preview=parent_preview)
    return session.snapshot(),dict(record,selected_proposal=None,proposal_results=history,parent_preview=parent_preview)


def run(job,frame='000000',*,operation='split',max_mp=1.,max_edits=128,device='cuda',backend=None,split_fraction=.5,child_normals='adaptive',split_placement='fixed',normal_map=None,contextual=False,fit_steps=12,color_solver="adam",loss_aware=False,max_new=None,local_groups=8,child_cost=1e-8,geometry_refine=False,enhanced=False,geometry_solver="gradient"):
    if operation not in ('split','merge') or type(max_edits) is not int or not 1<=max_edits<=4096 or not math.isfinite(max_mp) or max_mp<0:raise ValueError('invalid topology settings')
    if type(contextual) is not bool or type(fit_steps) is not int or not 1<=fit_steps<=64 or (contextual and operation!='split'):raise ValueError('invalid contextual settings')
    if color_solver not in ("adam","direct","cached") or (color_solver!="adam" and not contextual):raise ValueError("invalid color solver settings")
    if type(loss_aware) is not bool or (loss_aware and not contextual) or type(local_groups) is not int or not 1<=local_groups<=32 or (max_new is not None and (type(max_new) is not int or not 0<=max_new<=4096)) or not math.isfinite(child_cost) or child_cost<0:raise ValueError('invalid loss-aware settings')
    if not loss_aware and (max_new is not None or local_groups!=8 or child_cost!=1e-8):raise ValueError('local settings require loss-aware mode')
    if type(geometry_refine) is not bool or (geometry_refine and not loss_aware):raise ValueError('geometry refinement requires loss-aware mode')
    if geometry_solver not in ('gradient','lm') or (geometry_solver!='gradient' and not geometry_refine):raise ValueError('geometry solver requires geometry refinement')
    if split_placement not in ('fixed','adaptive','multisource'):raise ValueError('invalid placement profile')
    if child_normals not in ('adaptive','shared') or not math.isfinite(split_fraction) or not 0<split_fraction<=.8:raise ValueError('invalid split profile')
    if device!='cuda' and (device!='cpu' or backend is None):raise ValueError('CPU mode requires injected test backend')
    from raster_backend import RasterBackend
    from contribution_weights import attribute
    raster=RasterBackend() if backend is None else backend
    job=Path(job).resolve();ply,v,rgb,fg,bg,K,depth_size,_=reference(job,frame,max_mp,enhanced=True) if enhanced else reference(job,frame,max_mp); sha=digest(ply)
    required='x y z nx ny nz f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'.split()
    if enhanced:required=[k for k in required if k not in ('nx','ny','nz')]
    if set(v.dtype.names)!=set(required):raise ValueError('unsupported PLY attributes for topology edits')
    if not enhanced and any(np.any(v[k]!=0) for k in ('nx','ny','nz')):raise ValueError('nonzero exported PLY normals unsupported')
    def ten(x):return torch.as_tensor(np.array(x,copy=True),device=device,dtype=torch.float32)
    def cpu(x):return x.detach().cpu().numpy()
    state=dict(ids=np.arange(len(v),dtype=np.int64),means=columns(v,('x','y','z')).astype(np.float32),scales=cpu(ten(columns(v,('scale_0','scale_1','scale_2'))).exp()),quats=columns(v,('rot_0','rot_1','rot_2','rot_3')).astype(np.float32),opacities=cpu(ten(v['opacity']).sigmoid()),colors=rgb_from_sh(columns(v,RGB_FIELDS)).astype(np.float32))
    if enhanced:
        from enhanced_ply import to_linear
        raw=.5+0.28209479177387814*columns(v,RGB_FIELDS)
        if np.any((raw<-1e-6)|(raw>1+1e-6)):raise ValueError('out-of-range native SHARP colors')
        state['colors']=to_linear(np.clip(raw,0,1))
    GaussianStore.validate(state)
    if np.any(state['means'][:,2]<=0) or (not enhanced and np.any((state['opacities']<.0001)|(state['opacities']>.9999))):raise ValueError('unsupported camera depth or opacity')
    meta=json.loads((job/'animation.json').read_text());h,w=rgb.shape[:2];dw,dh=depth_size
    with np.load(job/'cache'/(frame+'.npz'),allow_pickle=False) as data:d=data['depth'].astype(np.float32)*float(meta.get('metric_scale',1))
    valid=np.isfinite(d)&(d>0)&(d>=float(meta.get('near') or 0));far=float(meta.get('far') or 0)
    if far:valid &= d<=far
    dk=K.copy();dk[0]*=dw/w;dk[1]*=dh/h;dk[0,2]-=.5;dk[1,2]-=.5
    depth=ten(np.where(valid,d,np.nan)); dt=np.asarray(Image.fromarray(d).resize((w,h),Image.Resampling.NEAREST),dtype=np.float32)
    D=ten(dk); view=torch.eye(4,device=device)[None]; intr=ten(K)[None]; target=ten(rgb)/255.;
    if enhanced:target=ten(to_linear(rgb.astype(np.float32)/255.))
    mask=torch.as_tensor(fg,device=device)
    opts=dict(near_plane=max(float(state['means'][:,2].min())*.1,1e-8),packed=True,rasterize_mode='classic')
    def geometry(s):return tuple(ten(s[k]) for k in ('means','quats','scales','opacities','colors'))
    def evidence(s):
        p,q,sc,_,_=geometry(s);e=surface_evidence(p,sc,q,depth,D,radius=2.)
        good=e['surface_input_valid']&e['footprint_bound_valid']&(e['footprint_missing_bound']==0)&(e['footprint_max_log_jump_bound']<=.05)&(e['surface_center_log_error_subpixel']<=.03)&(e['relative_axial_support']<=.1)&torch.isfinite(e['depth_normal']).all(1)
        # Require a surface-like covariance, aligned with the observed normal.
        good &= torch.isfinite(e['gs_depth_normal_angle_deg'])&(e['gs_depth_normal_angle_deg']<=25)
        return cpu(good),cpu(e['depth_normal'])
    external_sampler=None; normal_report=None
    if normal_map is not None:
        from normal_input import load_aligned_normals
        from geometry_sampler import GeometrySampler
        nm,_,normal_report=load_aligned_normals(normal_map,job/'cache'/(frame+'.png'),(dh,dw))
        external_sampler=GeometrySampler(depth,[[1,0,0],[0,1,0]],normals=ten(nm),jump=.05,normal_angle=25.)
        del nm
    p,q,s,o,c=geometry(state)
    def visibility(colors):
        r,a,_=raster(p,q,s,o,colors,view,intr,w,h,**opts);return r[0],a[0,...,0]
    scores=attribute(visibility,c,target,mask,torch)
    detail=None
    if operation=='split' and split_placement=='multisource':
        from split_detail import residual_tensors
        with torch.no_grad():
            base_rgb,_=visibility(c)
            detail=residual_tensors(target,base_rgb,mask)
            del base_rgb
    del p,q,s,o,c
    good,normals=evidence(state);good &= scores['visible_mass']>.01
    if enhanced:good &= (state['opacities']>=.0001)&(state['opacities']<=.9999)
    limit=min(max_edits,max(1,int(len(v)*.02)))
    if loss_aware:limit=min(limit,local_groups)
    context_report=None; fit_reports=[];geometry_reports=[];parent_comparator=None
    if contextual:
        from contextual_density import rank
        groups,context_report=rank(state,good,normals,scores,limit,device)
    elif operation=='split':
        ids=np.flatnonzero(good&(scores['mean_residual']>.005));ids=ids[np.argsort(-scores['weighted_residual'][ids],kind='stable')[:limit]]
        groups=ids
    else:groups=compatible_pairs(state,good,normals,limit=limit)
    # Bounded proposal preparation; post-check every child and reject a group
    # if any of its children intersects an invalid/discontinuous footprint.
    prepared=[]; fixed_prepared=[]; placement_count=0; placement_fractions=[]
    sampler=None; appearance_count=0; external_count=0
    if operation=='split' and len(groups) and (child_normals=='adaptive' or split_placement in ('adaptive','multisource')):
        from surface_evidence import _depth_fields
        from geometry_sampler import GeometrySampler
        _,_,dn=_depth_fields(depth,D,.05)
        sampler=GeometrySampler(depth,[[1,0,0],[0,1,0]],normals=dn,jump=.05,normal_angle=25.)
    plans=[None]*len(groups)
    if operation=='split' and split_placement in ('adaptive','multisource') and len(groups):
        from adaptive_split import plan
        plans=plan(state,groups,normals[groups],sampler,D,fraction=split_fraction)
        if detail is not None:
            from split_detail import appearance_plan
            missing=[i for i,x in enumerate(plans) if x is None]
            photo_K=K.copy();photo_K[:2,2]-=.5
            alternatives=appearance_plan(state,groups[missing],normals[groups[missing]],photo_K,detail,fraction=split_fraction)
            for i,alternative in zip(missing,alternatives):
                if alternative is not None:plans[i]=alternative;appearance_count+=1
    del detail
    for group,placement in zip(groups,plans):
        try:
            patch=split(state,[group],normals[[group]],fraction=split_fraction,start_id=len(v)) if operation=='split' else merge(state,[group],start_id=len(v))
            fixed=patch
            if placement is not None:
                direction,fraction=placement
                try:
                    patch=split(state,[group],normals[[group]],fraction=fraction,directions=direction[None],start_id=len(v))
                    placement_count+=1;placement_fractions.append(fraction)
                except (ValueError,np.linalg.LinAlgError):patch=fixed
            prepared.append(patch);fixed_prepared.append(fixed)
        except (ValueError,np.linalg.LinAlgError):continue
    def assemble(patches):
        add={k:np.concatenate([x['add'][k] for x in patches]) for k in state}
        add['ids']=np.arange(len(v),len(v)+len(add['ids']),dtype=state['ids'].dtype)
        lineage=[parents for p in patches for parents in p['parents'].values()]
        return dict(remove=np.concatenate([p['remove'] for p in patches]),add=add,parents={int(i):p for i,p in zip(add['ids'],lineage)})
    accepted=[]; variants=[]; fixed_variants=[]; oriented_count=0; observed_count=0
    if prepared:
        base=assemble(prepared)['add']
        base_ok=evidence(base)[0].reshape(len(prepared),-1).all(1)
        fixed_ok=base_ok.copy()
        if placement_count:
            fixed_ok=evidence(assemble(fixed_prepared)['add'])[0].reshape(len(prepared),-1).all(1)
        adjusted=base; oriented=np.zeros(len(prepared),bool); adjusted_ok=base_ok.copy()
        if operation=='split' and child_normals=='adaptive':
            # Native inverse-Z-derived normals at the actual child centers.
            # Do not snap child centers onto a monocular prior or move a hidden layer.
            obs=sampler.sample_xyz(ten(base['means']),D)
            observed=obs['normals']
            if external_sampler is not None:
                from split_detail import corroborate
                ext=external_sampler.sample_xyz(ten(base['means']),D)
                observed,corroborated=corroborate(obs,ext)
                external_count=int((corroborated&((obs['depth'].log()-ten(base['means'])[:,2].log()).abs()<=.03)).sum().item())
                del ext
            ns=cpu(observed).copy(); near=cpu(obs['valid']&((obs['depth'].log()-ten(base['means'])[:,2].log()).abs()<=.03))
            ns[~near]=np.nan
            observed_count=int(np.isfinite(ns).all(1).reshape(-1,2).all(1).sum())
            adjusted,oriented=orient_split_children(base,ns)
            if oriented.any():
                rows=np.repeat(oriented,2)
                adjusted_ok[oriented]=evidence({k:v[rows] for k,v in adjusted.items()})[0].reshape(-1,2).all(1)
            del obs
        # Keep the actual post-checked arrays; never recompute eigensystems
        # after admission. Shared covariance is a conservative fallback.
        for i,p in enumerate(prepared):
            width=len(p['add']['ids']);sl=slice(i*width,(i+1)*width)
            if oriented[i] and adjusted_ok[i]:
                accepted.append(dict(remove=p['remove'],add={k:v[sl].copy() for k,v in adjusted.items()},parents=p['parents']))
                variants.append(p if base_ok[i] else accepted[-1]);oriented_count+=1
            elif base_ok[i]:
                accepted.append(p);variants.append(p)
            elif fixed_ok[i]:
                accepted.append(fixed_prepared[i]);variants.append(fixed_prepared[i])
            else:continue
            fixed_variants.append(fixed_prepared[i] if fixed_ok[i] else variants[-1])
    if sampler is not None:del sampler,dn
    proposals=[]; proposal_profiles=[]
    for count in dict.fromkeys([len(accepted),len(accepted)//2,1] if accepted and not loss_aware else []):
        if count<=0:continue
        proposals.append(assemble(accepted[:count]));proposal_profiles.append('preferred')
        if any(a is not b for a,b in zip(accepted[:count],variants[:count])):
            proposals.append(assemble(variants[:count]));proposal_profiles.append('shared-fallback')
        if placement_count and any(a is not b for a,b in zip(variants[:count],fixed_variants[:count])):
            proposals.append(assemble(fixed_variants[:count]));proposal_profiles.append('fixed-placement-fallback')
    if contextual and len(groups):
        from contextual_density import fit_rows
        def fit(st,rows):
            pp,qq,ss,oo,cc=geometry(st)
            latest={}
            sparse_enabled=color_solver=='cached' and callable(getattr(raster,'prepare_sparse_colors',None)) and raster.capabilities().get('sparse_color_api_available',False)
            def rr(colors,opacities):
                r,a,meta=raster(pp,qq,ss,opacities,colors,view,intr,w,h,**opts)
                if sparse_enabled:latest['meta']=meta
                return r[0],a[0,...,0]
            def prepare(pixels):
                return raster.prepare_sparse_colors(latest.pop('meta'),pixels,len(st['ids']))
            return fit_rows(st,rows,rr,target,mask,torch.as_tensor(bg,device=device),fit_steps,device,solver=color_solver,prepare_sparse=prepare if sparse_enabled else None)
    if contextual and len(groups) and not loss_aware:
        colors,info=fit(state,groups);fit_reports.append(dict(profile='parent-color',**info))
        original_proposals=proposals;original_profiles=proposal_profiles
        parent=dict(ids=state['ids'][groups],attributes=dict(colors=colors))
        sufficient=info['support_relative_gain']>=.8
        if not sufficient and original_proposals:parent_comparator=parent
        proposals=[parent] if sufficient else [];proposal_profiles=['parent-color'] if sufficient else []
        # Defer the extra full-scene fit until it is actually needed.
        if original_proposals:
            patch=original_proposals[0]
            def fitted_children():
                trial=GaussianStore(state).candidate(remove=patch['remove'],add=patch['add']).snapshot()
                rows=np.flatnonzero(np.isin(trial['ids'],patch['add']['ids']))
                child_colors,info=fit(trial,rows);fit_reports.append(dict(profile='child-color',**info))
                return dict(patch,add=dict(patch['add'],colors=child_colors))
            proposals.append(fitted_children);proposal_profiles.append('child-color')
        proposals.extend(original_proposals);proposal_profiles.extend(original_profiles)
        if not sufficient:proposals.append(parent);proposal_profiles.append('parent-color-fallback')
    out=job/'refinement'/('topology-'+uuid.uuid4().hex[:12]);out.mkdir(parents=True,exist_ok=False)
    def render(st,*_):
        with torch.no_grad():
            r,a,_=raster(*geometry(st),view,intr,w,h,render_mode='RGB+ED',**opts)
            if r.shape!=(1,h,w,4) or a.shape!=(1,h,w,1):raise ValueError('invalid topology raster')
            return cpu(r[0,...,:3]),cpu(a[0,...,0]),cpu(r[0,...,3])
    evaluator=RasterEvaluator(render,dict(K=K.tolist(),width=w,height=h,view=np.eye(4).tolist()),dict(**opts,source_sha256=sha,backend=raster.version),cpu(target),fg,dt,background=bg)
    if loss_aware:
        from local_geometry import propose_geometry
        def refine_geometry(st,rows):
            subset={k:v[rows] for k,v in st.items()}
            ok,ns=evidence(subset)
            if not ok.all():return
            def render_rgb(p,q,s,o,c):
                r,_,_=raster(p,q,s,o,c,view,intr,w,h,**opts);return r[0]
            diagnostics=dict(ids=[int(x) for x in subset['ids']]);geometry_reports.append(diagnostics)
            for name,attrs in propose_geometry(st,rows,ns,render_rgb,target,mask,device=device,solver=geometry_solver,diagnostics=diagnostics):
                proposed=dict(subset,**attrs)
                # Check the final and intermediate footprints; this is a
                # sampled path guard, not a continuous swept-volume proof.
                midpoint=dict(subset,**{k:((subset[k]+v)*.5).astype(v.dtype) for k,v in attrs.items()})
                if not evidence(proposed)[0].all() or not evidence(midpoint)[0].all():continue
                trial=GaussianStore(st).candidate(ids=subset['ids'],attributes=attrs).snapshot()
                colors,info=fit(trial,rows)
                yield name,dict(attrs,colors=colors),dict(info,geometry_step=name,geometry_solver=geometry_solver,geometry_limits=dict(position_mahalanobis=.25,log_tangent_scale=.12,opacity_logit=.15),midpoint_and_endpoint_admitted=True)
        from loss_aware_topology import optimize_local
        from topology_moments import multi_split
        existing={int(p['remove'][0]):(p,q,r) for p,q,r in zip(accepted,variants,fixed_variants)}
        planned={int(state['ids'][g]):x for g,x in zip(groups,plans)}
        normal_by_id={int(state['ids'][g]):normals[g] for g in groups}
        def local_proposals(current,row,next_id,remaining):
            parent=int(current['ids'][row]);normal=normal_by_id[parent]
            seen=set()
            for profile,patch in zip(('split-2-preferred','split-2-shared','split-2-fixed'),existing.get(parent,())):
                if id(patch) in seen:continue
                seen.add(id(patch));add=dict(patch['add'],ids=np.arange(next_id,next_id+2,dtype=current['ids'].dtype))
                yield profile,dict(remove=current['ids'][[row]],add=add,parents={int(i):[parent] for i in add['ids']})
            placement=planned[parent];direction,fraction=(None,split_fraction) if placement is None else placement
            for count in (3,4):
                if count-1>remaining:continue
                try:patch=multi_split(current,row,normal,count=count,fraction=fraction,start_id=next_id,direction=direction)
                except (ValueError,np.linalg.LinAlgError):continue
                if evidence(patch['add'])[0].all():yield f'split-{count}-shared',patch
        # No candidates: fit is never called. Keep exactly the same R0 gate.
        final,decision=optimize_local(state,state['ids'][groups],local_proposals,fit if len(groups) else None,evaluator,out/'transaction',budget=limit if max_new is None else max_new,child_cost=child_cost,refine=refine_geometry if geometry_refine else None)
        proposal_profiles=[]
    else:
        final,decision=transact(state,proposals,evaluator,operation,out/'transaction',budget=limit,parent_comparator=parent_comparator)
    output=None; normal_output=None; vr_asset=None; vr_asset_error=None
    if digest(ply)!=sha:raise RuntimeError('source PLY changed')
    if enhanced:
        from pipeline import Cache
        if not Cache(job).valid('cache'):raise RuntimeError('source cache changed during evaluation')
    if decision['status']=='accepted':
        dest=out/(frame+'.ply')
        if enhanced:
            from enhanced_ply import write as write_enhanced
            f=float(meta['frames'][0]['focal_px']);write_enhanced(dest,final,f,dw,dh,source_vertices=v,original_state=state)
        else:write_ply(dest,final)
        output=str(dest)
        if digest(ply)!=sha:dest.unlink();raise RuntimeError('source PLY changed during export')
        try:
            if normal_map is not None or split_placement=='multisource':
                # Persist observations in final PLY row order, not original image space.
                # A depth/visibility gate is a surface hypothesis, not proof of first hit.
                from adaptive_confidence import _rotation
                from geometry_sampler import GeometrySampler
                from surface_evidence import _depth_fields
                from split_detail import corroborate
                pp,qq,ss,oo,cc=geometry(final)
                def final_visibility(colors):
                    r,a,_=raster(pp,qq,ss,oo,colors,view,intr,w,h,**opts);return r[0],a[0,...,0]
                vs=attribute(final_visibility,cc,target,mask,torch,return_tensors=True)['visible_mass']
                admitted,_=evidence(final)
                _,_,dn=_depth_fields(depth,D,.05)
                sm=GeometrySampler(depth,[[1,0,0],[0,1,0]],normals=dn,jump=.05,normal_angle=25.)
                fields={k:[] for k in ('normal_geometry_camera','normal_depth_camera','normal_external_camera','normal_geometry_local','normal_depth_local','normal_external_local','external_corroborated','surface_observation_valid')}
                for i in range(0,len(pp),8192):
                    sl=slice(i,i+8192);obs=sm.sample_xyz(pp[sl],D);n=obs['normals'];R=_rotation(qq[sl]/qq[sl].norm(dim=1,keepdim=True))
                    axis=R.gather(2,ss[sl].argmin(1)[:,None,None].expand(-1,3,1))[...,0]
                    axis=torch.where(((axis*n).sum(1)<0)[:,None],-axis,axis)
                    good=torch.as_tensor(admitted[sl],device=device)&(vs[sl]>.01)&obs['normal_valid']&((obs['depth'].log()-pp[sl,2].log()).abs()<=.03)
                    ext=torch.full_like(n,float('nan')); agree=torch.zeros_like(good)
                    if external_sampler is not None:
                        eo=external_sampler.sample_xyz(pp[sl],D);ext=eo['normals'];_,agree=corroborate(obs,eo);agree &= good
                    def local(x):return (R.transpose(1,2)@x[...,None])[...,0]
                    for key,value in (('normal_geometry_camera',axis),('normal_depth_camera',n),('normal_external_camera',ext),('normal_geometry_local',local(axis)),('normal_depth_local',local(n)),('normal_external_local',local(ext))):
                        fields[key].append(cpu(torch.where(good[:,None],value,float('nan'))))
                    fields['external_corroborated'].append(cpu(agree));fields['surface_observation_valid'].append(cpu(good))
                from pipeline import Cache
                if not Cache(job).valid('cache'):raise RuntimeError('source cache changed before observation export')
                normal_dest=out/(frame+'.surface-normals.npz')
                with normal_dest.with_suffix('.partial').open('xb') as f:
                    np.savez(f,ids=final['ids'],ply_sha256=digest(dest),image_sha256=digest(job/'cache'/(frame+'.png')),depth_sha256=digest(job/'cache'/(frame+'.npz')),external_normal_sha256=normal_report['sha256'] if normal_report else '',depth_K=dk,normal_convention='camera_xyz_right_down_forward',schema_version=1,**{k:np.concatenate(v) for k,v in fields.items()})
                if not Cache(job).valid('cache'):raise RuntimeError('source cache changed during observation export')
                normal_dest.with_suffix('.partial').rename(normal_dest);normal_output=str(normal_dest)
            if digest(ply)!=sha:raise RuntimeError('source PLY changed during observation export')
        except Exception:
            dest.unlink(missing_ok=True)
            (out/(frame+'.surface-normals.npz')).unlink(missing_ok=True)
            (out/(frame+'.surface-normals.partial')).unlink(missing_ok=True)
            raise
    if enhanced and output is not None:
        # Optional handoff must not invalidate an otherwise accepted candidate.
        from vr_asset import publish
        try:
            vr_asset=str(publish(dest,final['ids'],focal=float(meta['frames'][0]['focal_px']),width=dw,height=dh,source_sha256=sha,normals=normal_output))
        except Exception as exc:
            vr_asset_error=str(exc)
    report=dict(vr_asset=vr_asset,vr_asset_error=vr_asset_error,output_sha256=digest(output) if output else None,base_retained=True,color_space='linearRGB' if enhanced else 'legacy_direct_rgb',native_enhanced=enhanced,contextual=context_report,local_color_fits=fit_reports,selected_profile=proposal_profiles[decision['selected_proposal']] if decision.get('selected_proposal') is not None else decision.get('selected_profile'),loss_aware=loss_aware,geometry_refine=geometry_refine,geometry_solver=geometry_solver,geometry_solver_reports=geometry_reports,status=decision['status'],operation=operation,source=str(ply),source_sha256=sha,output=output,initial_count=len(v),final_count=len(final['ids']),proposed_groups=len(groups),post_admitted_groups=len(accepted),split_fraction=split_fraction,split_placement=split_placement,adaptive_placement_proposals=placement_count,appearance_direction_proposals=appearance_count,external_normal_corroborated_children=external_count,external_normal_map=normal_report,surface_normal_artifact=normal_output,adaptive_placement_fractions=placement_fractions,child_normal_mode=child_normals,child_normal_observed_groups=observed_count,child_normal_oriented_proposals=oriented_count,proposal_profiles=proposal_profiles,transaction=decision,checkpoint=str(out/'transaction'/'head.json'),validation_device=device,limitations='Single view; expected Z is a prior diagnostic; moment mass is a surrogate; no novel-view guarantee.')
    atomic_report(out/'report.json',report);return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--frame',default='000000');p.add_argument('--operation',choices=['split','merge'],default='split');p.add_argument('--max-mp',type=float,default=1.);p.add_argument('--max-edits',type=int,default=128);p.add_argument('--split-fraction',type=float,default=.5);p.add_argument('--child-normals',choices=['adaptive','shared'],default='adaptive');p.add_argument('--split-placement',choices=['fixed','adaptive','multisource'],default='fixed');p.add_argument('--normal-map',type=Path);p.add_argument('--contextual',action='store_true');p.add_argument('--fit-steps',type=int,default=12);p.add_argument('--color-solver',choices=['adam','direct','cached'],default='adam');p.add_argument('--loss-aware',action='store_true');p.add_argument('--max-new',type=int);p.add_argument('--local-groups',type=int,default=8);p.add_argument('--child-cost',type=float,default=1e-8);p.add_argument('--geometry-refine',action='store_true');p.add_argument('--geometry-solver',choices=['gradient','lm'],default='gradient');p.add_argument('--enhanced',action='store_true');p.add_argument('--summary-output',type=Path);a=p.parse_args();report=run(a.job,a.frame,operation=a.operation,max_mp=a.max_mp,max_edits=a.max_edits,split_fraction=a.split_fraction,child_normals=a.child_normals,split_placement=a.split_placement,normal_map=a.normal_map,contextual=a.contextual,fit_steps=a.fit_steps,color_solver=a.color_solver,loss_aware=a.loss_aware,max_new=a.max_new,local_groups=a.local_groups,child_cost=a.child_cost,geometry_refine=a.geometry_refine,enhanced=a.enhanced,geometry_solver=a.geometry_solver)
    if a.summary_output:atomic_report(a.summary_output,report)
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()

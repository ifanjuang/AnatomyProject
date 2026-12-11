"""Conservative human depth guidance on the exact processed DP2 pixel grid."""
import numpy as np
import json
from scipy.ndimage import gaussian_filter, distance_transform_edt
from pathlib import Path
from metric_integrity import digest


def fuse(depth, human, alpha, strength=.65, detail=.85, confidence_map=None):
    d,h,a=[np.asarray(x,dtype=np.float32) for x in (depth,human,alpha)]
    if d.ndim!=2 or h.shape!=d.shape or a.shape!=d.shape: raise ValueError('Human guidance must match processed RGB grid')
    if not (0<=strength<=1 and 0<=detail<=1): raise ValueError('Invalid guidance strength')
    if not np.isfinite(a).all() or np.any((a<0)|(a>1)): raise ValueError('Invalid alpha')
    valid=np.isfinite(d)&(d>0)&np.isfinite(h)&(h>0)&(a>.8)
    if valid.sum()<128: raise ValueError('Insufficient overlapping human depth')
    ld=np.zeros_like(d); lh=np.zeros_like(h)
    ld[valid]=np.log(d[valid]); lh[valid]=np.log(h[valid])
    offset=float(np.median((ld-lh)[valid])); lh[valid]+=offset
    # Mask-normalized filtering; taper near invalid pixels and depth boundaries.
    sigma=max(1.,np.sqrt(valid.sum())/45.)
    # Partition at depth jumps in either estimator; never blur across components.
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    ids=np.full(d.shape,-1,dtype=np.int32); ids[valid]=np.arange(valid.sum())
    edges=[]
    for left,right in ((np.s_[:,:-1],np.s_[:,1:]),(np.s_[:-1,:],np.s_[1:,:])):
        ok=valid[left]&valid[right]&(np.abs(ld[left]-ld[right])<.12)&(np.abs(lh[left]-lh[right])<.12)
        edges.append((ids[left][ok],ids[right][ok]))
    u=np.concatenate([e[0] for e in edges]); v=np.concatenate([e[1] for e in edges])
    _,labels=connected_components(coo_matrix((np.ones(len(u),dtype=np.uint8),(u,v)),shape=(valid.sum(),valid.sum())).tocsr(),directed=False)
    regions=np.zeros(d.shape,np.int32); regions[valid]=labels+1
    from scipy.ndimage import find_objects
    boxes=find_objects(regions)
    def low(x):
        out=np.zeros_like(x)
        for i,box in enumerate(boxes,1):
            if box is None: continue
            mask=regions[box]==i
            if mask.sum()<4: continue
            den=gaussian_filter(mask.astype(np.float32),sigma,mode='constant')
            value=gaussian_filter(np.where(mask,x[box],0),sigma,mode='constant')/np.maximum(den,1e-8)
            out[box][mask]=value[mask]
        return out
    residual=low(lh-ld)
    confidence=np.exp(-np.square((lh-ld-residual)/.18))
    taper=np.minimum(distance_transform_edt(valid)/max(2.,sigma),1.)
    weight=(a*confidence*taper*valid).astype(np.float32)
    if confidence_map is not None:
        c=np.asarray(confidence_map,dtype=np.float32)
        if c.shape!=d.shape or not np.isfinite(c).all() or np.any((c<0)|(c>1)): raise ValueError("Invalid normal confidence")
        weight*=c
    correction=np.clip(residual,-.25,.25)
    correction-= (1-detail)*np.minimum(np.abs(residual)/.1,1.)*np.clip(ld-low(ld),-.1,.1)
    correction=np.clip(correction,-.25,.25)
    out=d.copy(); out[valid]=d[valid]*np.exp(strength*weight[valid]*correction[valid])
    return out,dict(overlap=int(valid.sum()),relative_scale=float(np.exp(offset)),sigma_px=float(sigma),mean_weight=float(weight[valid].mean()),max_log_correction=float(np.max(np.abs(strength*weight[valid]*correction[valid]))))


def load_guidance(path, image, depth, focal=None, *, fusion="legacy", device="cpu", local_diagnostics_path=None, fusion_preset="balanced"):
    with np.load(path,allow_pickle=False) as data:
        if str(data['image_sha256'].item())!=digest(image): raise ValueError('Human guidance RGB digest mismatch')
        if str(data['convention'].item())!='camera_z_m_aligned': raise ValueError('Human guidance requires aligned camera Z in metres')
        source_contract=json.loads(str(data['source_contract'].item())) if 'source_contract' in data else None
        projection_status='declared_aligned_unverified_xyz'
        if (source_contract is not None and source_contract.get('projection_required')) or 'reference_intrinsics' in data or 'reprojection_report' in data:
            from camera_contract import intrinsics
            if 'reference_intrinsics' not in data or 'reprojection_report' not in data:
                raise ValueError('Incomplete pointmap camera validation metadata')
            recorded=np.asarray(data['reference_intrinsics'])
            if focal is None or recorded.shape!=(3,3) or not np.allclose(recorded,intrinsics(focal,depth.shape),rtol=1e-8,atol=1e-6):
                raise ValueError('Human guidance camera changed; regenerate from original pointmap')
            projection_report=json.loads(str(data['reprojection_report'].item()))
            if projection_report.get('accepted') is not True:raise ValueError('Unaccepted pointmap projection')
            projection_status='pointmap_reprojection_passed'
        if fusion in ('multiband','multiband-guarded','screened-guarded'):
            import torch
            from camera_contract import intrinsics
            from multiband_fusion import fuse_multiband
            from cross_source import depth_agreement,normal_agreement
            def tensor(x): return torch.as_tensor(np.asarray(x),dtype=torch.float32,device=device)
            reference,human,alpha=tensor(depth),tensor(data['depth']),tensor(data['alpha'])
            agreement=depth_agreement(reference,human,alpha)
            guarded=fusion!='multiband'
            fusion_name='screened_logz_guarded_v1' if fusion=='screened-guarded' else 'graph_multiband_guarded_v2'
            if guarded and (not agreement['accepted'] or projection_status!='pointmap_reprojection_passed'):
                return np.asarray(depth).copy(),dict(fusion=fusion_name,guidance_applied=False,reason='projection_unverified' if projection_status!='pointmap_reprojection_passed' else agreement['reason'],projection_status=projection_status,source_contract=source_contract,cross_source=agreement,requires_independent_validation=True)
            K=tensor(intrinsics(focal,depth.shape))
            admission=None; local_report=None; normal_mask=None
            if guarded:
                from local_admission import depth_admission
                admission,local_report=depth_admission(reference,human,alpha,agreement['log_scale'])
                if local_report['admitted']<128:
                    return np.asarray(depth).copy(),dict(fusion=fusion_name,guidance_applied=False,reason='insufficient_local_support',projection_status=projection_status,source_contract=source_contract,cross_source=agreement,local_admission=local_report,requires_independent_validation=True)
            normals=None; normal_diagnostic=None
            if 'normals' in data:
                if str(data['normal_convention'].item())!='camera_xyz_aligned': raise ValueError('Invalid normal convention')
                from normal_input import load_aligned_normals
                aligned,uncertainty,normal_report=load_aligned_normals(path,image,depth.shape)
                normals=tensor(aligned)
                normal_diagnostic=normal_agreement(reference,human,alpha,normals,tensor(intrinsics(focal,depth.shape))) if min(depth.shape)>=3 else None
                if normal_diagnostic is not None:
                    normal_diagnostic['uncertainty_semantics']='raw_unweighted' if uncertainty is not None else 'unavailable'
                if guarded:
                    from local_admission import normal_admission
                    normal_mask,local_normals=normal_admission(reference,human,alpha,normals,K,admission)
                    normal_report['local_admission']=local_normals
                    normals=torch.where(normal_mask[...,None],normals,float('nan')) if local_normals['admitted'] else None
                normal_report['applied_as_constraint']=normals is not None
            if fusion=='screened-guarded':
                from robust_fusion import solve
                from fusion_presets import resolve
                preset=resolve(fusion_preset)
                result,report=solve(reference,human,alpha,K,admission,agreement['log_scale'],preset['settings'],normals=normals)
                report['preset']=preset
            else:
                result,report=fuse_multiband(reference,human,alpha,K,normals=normals,log_scale=agreement['log_scale'] if guarded else None,admission=admission)
                report['guidance_applied']=True
            report.update(cross_source=agreement)
            if guarded:
                report['fusion']=fusion_name;report['local_admission']=local_report
                if local_diagnostics_path is not None:
                    import os,tempfile
                    target=Path(local_diagnostics_path);target.parent.mkdir(parents=True,exist_ok=True)
                    # Atomic diagnostic artifact; never publish partial arrays.
                    fd,tmp=tempfile.mkstemp(suffix='.npz',dir=target.parent);os.close(fd)
                    try:
                        arrays=dict(depth_weight=admission.cpu().numpy(),image_sha256=digest(image),guidance_sha256=digest(path),reference_intrinsics=intrinsics(focal,depth.shape),convention='local_agreement_weight_not_probability')
                        if normal_mask is not None:arrays['normal_admitted']=normal_mask.cpu().numpy()
                        if fusion=='screened-guarded' and report['guidance_applied']:
                            from deformation_field import build
                            field=build(reference,result,admission,human=human)
                            arrays.update({k:v.cpu().numpy() for k,v in field.items()})
                            report['deformation_field']=dict(convention='log_z_and_integer_pixel_derivatives',diagnostic_only=True,valid_pixels=int(field['deformation_valid'].sum()))
                        np.savez_compressed(tmp,**arrays);os.replace(tmp,target)
                    finally:
                        Path(tmp).unlink(missing_ok=True)
                    report['local_admission']['artifact']=dict(path=target.name,sha256=digest(target))
            if 'sampling_report' in data:report['sampling']=json.loads(str(data['sampling_report'].item()))
            if 'normals' in data: report['normal_map']=normal_report;report['normal_agreement']=normal_diagnostic
            if source_contract is not None: report['source_contract']=source_contract
            report['projection_status']=projection_status
            return result.cpu().numpy(),report
        if fusion != 'legacy': raise ValueError('Unknown human fusion')
        confidence=None
        if 'normals' in data:
            if str(data['normal_convention'].item())!='camera_xyz_aligned': raise ValueError('Invalid normal convention')
            from human_refinement import normal_confidence
            confidence=normal_confidence(depth,data['normals'],focal)
        result,report=fuse(depth,data['depth'],data['alpha'],confidence_map=confidence)
        if source_contract is not None: report['source_contract']=source_contract
        report['projection_status']=projection_status
        return result,report

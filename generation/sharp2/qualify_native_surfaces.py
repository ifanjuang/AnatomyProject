"""Export independent visible-surface Gaussian candidates from sealed 9E evidence.

No SHARP PLY, alignment report, CUDA or new inference required. The HD context
still comes from the existing preparation workflow. Neither provider is metric
truth; native frames are not registered or fused by this command.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from direct_xyz import build_xyz, build_depth, require
from direct_anatomy import export
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from prepare_9e_binding import sealed_npz
from source_adapters import sapiens_input_contract
from camera_contract import intrinsics


def run(case, output, *, point_report=None, dp2_report=None, mask_report=None,
        scene=False, stride=2, max_points=2_000_000):
    require(bool(point_report or dp2_report),'select a geometry source')
    require(not scene or (dp2_report and not point_report and not mask_report),'scene mode is DP2-only without subject mask')
    require(point_report or mask_report or scene,'DP2-only requires mask report or explicit scene mode')
    require(not mask_report or dp2_report,'mask report requires DP2')
    paths={}; reports={}; rows={}; seals={}
    def track(p):
        p=Path(p).resolve(strict=True); current=digest(p)
        require(p not in seals or seals[p]==current,'input changed'); seals[p]=current; return p
    for name,p in [('pointmap',point_report),('dp2',dp2_report),('mask',mask_report)]:
        if p is None:continue
        p=track(p); paths[name]=p; r=json.loads(p.read_text(encoding='utf-8-sig')); reports[name]=r
        if name=='pointmap':require(r['schema']=='sharp2.9e.pointmap_batch/1','invalid pointmap report')
        else:require(r['schema']=='sharp2.9e.evidence_batch/1' and r['stage']==name and r['execute'] is True,'invalid HD batch report')
        row=r['cases'][case];require(row['returncode']==0,'inference not complete')
        if name!='pointmap':require(row['status']=='evidence_ready','HD evidence not ready')
        rows[name]=row
    ctx=Path(next(iter(rows.values()))['context']).resolve(strict=True)
    require(all(Path(row['context']).resolve()==ctx for row in rows.values()),'context mismatch')
    ch=seals[track(ctx/'context.json')]; r,image,K=load(ctx); image=track(image); ih=seals[image]; hw=tuple(r['target_hw'])
    require(ih==r['rgb_sha256'],'HD RGB changed')
    require(hw[0]*hw[1]<=16_000_000,'HD raster budget exceeded')
    with Image.open(image) as im:rgb=np.array(im.convert('RGB'))
    root=Path(__file__).resolve().parent
    if root.name=='sharp2' and root.parent.name=='generation':root=root.parent.parent
    out=Path(output).resolve(); protected=[root,ctx,Path(r['job']).resolve(),*[p.parent for p in paths.values()]]
    artifacts={}
    for name,row in rows.items():
        p=track(row['artifact']); require(seals[p]==row['artifact_sha256'],'artifact changed'); artifacts[name]=p;protected.append(p.parent)
        if name=='pointmap':require(row['context_sha256']==ch,'pointmap context mismatch')
        else:
            rp=track(p.parent/'report.json'); sp,sr=sealed_npz(p.parent,'sharp2.hd_evidence/1',name)
            require(sp.resolve()==p and sr==row['report'] and sr['context_sha256']==ch and sr['rgb_sha256']==ih and tuple(sr['target_hw'])==hw,'HD evidence seal/context mismatch')
    require(not out.exists() and not any(out.is_relative_to(p) for p in protected),'fresh output outside inputs required')
    variants={}; alpha=None
    if point_report:
        row=rows['pointmap']; pr=reports['pointmap']
        with np.load(artifacts['pointmap'],allow_pickle=False) as a:
            require(str(a['image_sha256'].item())==ih and str(a['mask_sha256'].item())==row['mask_sha256'] and str(a['model_id'].item())==pr['model'] and str(a['model_revision'].item())==pr['revision'],'pointmap provenance mismatch')
            axes=np.asarray(a['axes'],dtype=float)
            require(axes.shape==(3,3) and np.isfinite(axes).all() and np.allclose(axes@axes.T,np.eye(3),atol=1e-6,rtol=0) and np.array_equal(axes,pr['axes_hypothesis']) and np.array_equal(a['rgb_to_map'],[[1,0,0],[0,1,0]]),'invalid explicit axes/grid')
            factor,contract=sapiens_input_contract(a)
            require(factor==1 and contract['pointmap_stage']=='metric_postprocessed','expected postprocessed pointmap')
            require(a['points'].dtype==np.float32 and a['points'].shape==(*hw,3),'expected exported float32 XYZ grid')
            p=(a['points']@axes.T).astype(np.float32); alpha=a['alpha']
        implicit=((row.get('camera_report') or {}).get('reprojection',{}).get('implicit_camera') or {}).get('intrinsics')
        footprint_K=intrinsics(implicit) if implicit is not None else None
        data=build_xyz(p,alpha,rgb,np.ones(hw,bool),stride,K=footprint_K,max_points=max_points)
        variants['sapiens_native']=(data,dict(source=contract,axes=axes.tolist(),axes_independently_validated=False,precision=pr.get('precision','unknown'),footprint_K=None if footprint_K is None else footprint_K.tolist(),center_policy='native XYZ; no ray reprojection'))
    if mask_report:
        with np.load(artifacts['mask'],allow_pickle=False) as a:
            require(str(a['image_sha256'].item())==ih and str(a['context_sha256'].item())==ch,'mask embedded seal mismatch'); m=a['alpha']
        if alpha is not None:require(np.array_equal(m,alpha),'pointmap/DP2 mask mismatch')
        alpha=m
    if scene:alpha=np.ones(hw,np.float32)
    if dp2_report:
        with np.load(artifacts['dp2'],allow_pickle=False) as a:
            require(str(a['representation'].item())=='camera_z_m' and str(a['image_sha256'].item())==ih and str(a['context_sha256'].item())==ch and np.allclose(intrinsics(a['reference_intrinsics']),K,rtol=0,atol=1e-8),'DP2 embedded camera/context mismatch')
            z=a['depth'];require(z.shape==hw,'DP2 raster mismatch')
        data=build_depth(z,alpha,rgb,np.ones(hw,bool),K,stride,max_points=max_points)
        variants['dp2_native']=(data,dict(source=rows['dp2']['report']['model'],reference_K=K.tolist(),center_policy='native camera Z unprojected with sealed K'))
    def verify_inputs():
        require(all(digest(p)==h for p,h in seals.items()),'input changed')
    verify_inputs(); out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.native_surface_candidates/1',status='incomplete',case=case,grid_hw=list(hw),stride=stride,domain='scene' if scene else 'subject',input_sha256={str(p):h for p,h in seals.items()},variants={},metric_validated=False,independent_view_validated=False,geometry_published=False,F_ready=False)
    try:
        def write(name,data,meta):
            folder=out/name;folder.mkdir(); path=folder/'surface.ply';export(path,data)
            samples=folder/'samples.npz';np.savez_compressed(samples,uv=data['uv'],normal=data['normal'])
            report['variants'][name]=dict(**meta,gaussians=len(data['means']),ply=str(path.relative_to(out)),ply_sha256=digest(path),samples_sha256=digest(samples),color_encoding='sRGB_SH0',quaternion='WXYZ',scale_encoding='log',opacity_encoding='logit')
        for name,(data,meta) in variants.items():write(name,data,meta)
        if len(variants)==2:
            mask=np.ones(hw,bool)
            for data,_ in variants.values():
                local=np.zeros(hw,bool);x,y=data['uv'].T;local[y,x]=True;mask &= local
            report['common_uv_rows']=int(mask.sum())
            if mask.any():
                for name,(data,meta) in variants.items():
                    x,y=data['uv'].T; keep=mask[y,x]; write(name+'_matched',{k:v[keep] for k,v in data.items()},dict(meta,support='same retained source pixels, unregistered native frames'))
        verify_inputs();report['status']='diagnostic_complete'
    except BaseException:
        report['status']='blocked';raise
    finally:atomic_manifest(out/'report.json',report)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--case',required=True);p.add_argument('--output',required=True)
    for n in ('point-report','dp2-report','mask-report'):p.add_argument('--'+n)
    p.add_argument('--scene',action='store_true');p.add_argument('--stride',type=int,default=2);p.add_argument('--max-points',type=int,default=2_000_000)
    a=p.parse_args();print(json.dumps(run(**vars(a)),indent=2,allow_nan=False))

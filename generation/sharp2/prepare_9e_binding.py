"""9E evidence adapters for existing sealed Sharp2 HD and RealDenseFace artifacts.
No external model installation, inferred UV chart, automatic anatomical region
labelling, or cross-template fitting. Explicit provenance remains mandatory.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from camera_contract import intrinsics
from hd_context import load as load_context
from metric_integrity import digest, verify as verify_metric_row
from normal_input import load_aligned_normals
from facial_replay import replay
from canonical_topology import match
from qualify_real_binding import require, read_json, write_json, new_output, MESH


def sealed_npz(folder, schema, mode):
    p=Path(folder).resolve(strict=True);r=read_json(p/'report.json');f=p/'evidence.npz'
    require(r['schema']==schema and r['mode']==mode and r['artifact_sha256']==digest(f),'invalid HD evidence seal')
    return f,r


def pack_observation(context,depth_dir,normal_dir,mask_dir,regions,output,*,anatomy_variant=None,depth_mode='dp2'):
    """Use existing HD evidence worker output; regions are independent labelled pixels."""
    ctx=Path(context).resolve(strict=True);r,image,K=load_context(ctx);hw=tuple(r['target_hw']);h=digest(image);ch=digest(ctx/'context.json')
    d,dr=sealed_npz(depth_dir,'sharp2.hd_evidence/1','dp2');n,nr=sealed_npz(normal_dir,'sharp2.hd_evidence/1','normals');m,mr=sealed_npz(mask_dir,'sharp2.hd_evidence/1','mask')
    regions=Path(regions).resolve(strict=True);paths=[ctx/'context.json',image,d,n,m,regions,*[p.parent/'report.json' for p in (d,n,m)]];hashes={str(p):digest(p) for p in paths}
    for rr in (dr,nr,mr):require(rr['rgb_sha256']==h and rr['context_sha256']==ch and tuple(rr['target_hw'])==hw,'HD evidence context mismatch')
    with np.load(d,allow_pickle=False) as a:
        require(str(a['representation'].item())=='camera_z_m' and str(a['image_sha256'].item())==h and str(a['context_sha256'].item())==ch and np.allclose(intrinsics(a['reference_intrinsics']),K,rtol=0,atol=1e-8),'HD depth camera mismatch');z=a['depth']
    with np.load(n,allow_pickle=False) as a:
        require(str(a['context_sha256'].item())==ch and np.allclose(intrinsics(a['reference_intrinsics']),K,rtol=0,atol=1e-8),'HD normal camera mismatch')
    normals,_,normal_report=load_aligned_normals(n,image,hw)
    with np.load(m,allow_pickle=False) as a:
        require(str(a['image_sha256'].item())==h and str(a['context_sha256'].item())==ch,'HD mask context mismatch');alpha=a['alpha']
    with np.load(regions,allow_pickle=False) as a:
        require(str(a['image_sha256'].item())==h and np.allclose(intrinsics(a['K']),K,rtol=0,atol=1e-8),'region image/camera mismatch');region=a['region'];allowed=a['allowed'];namespace=str(a['region_namespace'].item())
    require(region.shape==allowed.shape==alpha.shape==z.shape==hw and region.dtype.kind in 'iu' and allowed.dtype==bool and bool(namespace),'invalid region data')
    require(depth_mode in ('dp2','sapiens','hybrid') and (depth_mode=='dp2')==(anatomy_variant is None),'explicit sealed variant needed for Sapiens/hybrid')
    if anatomy_variant is not None:
        variant=Path(anatomy_variant).resolve(strict=True);parent=read_json(variant.parent/'report.json');vr=read_json(variant/'report.json');maps=variant/'maps.npz'
        require(parent['schema']=='sharp2.hd_anatomy_qualification/1' and parent['status']=='diagnostic_complete' and variant.name in parent['variants'] and vr['maps_sha256']==digest(maps),'invalid Sapiens/DP2 variant seal')
        expected={'context':ch,'image':h,'dp2':digest(d),'normals':digest(n)}
        require(all(parent['input_sha256'].get(k)==value for k,value in expected.items()),'anatomy variant source mismatch')
        require(vr.get('relative_scale_applied') is True,'Sapiens depth scale not aligned to DP2')
        if depth_mode=='hybrid':require(vr.get('normal_gate') in ('candidate_corroborated','no_supported_detail'),'hybrid normals not qualified')
        for p in (maps,variant/'report.json',variant.parent/'report.json'):hashes[str(p)]=digest(p)
        with np.load(maps,allow_pickle=False) as a:
            require(str(a['image_sha256'].item())==h and np.allclose(intrinsics(a['K']),K,rtol=0,atol=1e-8),'anatomy variant camera mismatch')
            z=a[depth_mode];variant_alpha=a['alpha']
        require(z.shape==variant_alpha.shape==hw and np.isfinite(variant_alpha).all() and np.all((variant_alpha>=0)&(variant_alpha<=1)),'invalid anatomy variant arrays')
        alpha=np.minimum(alpha,variant_alpha)
    require(np.isfinite(alpha).all() and np.all((alpha>=0)&(alpha<=1)),'invalid alpha')
    core=(alpha>.8)&allowed&(region>=0)&np.isfinite(z)&(z>0)&np.isfinite(normals).all(-1)
    require(core.any(),'no overlapping observation support')
    require(all(digest(p)==sha for p,sha in hashes.items()),'source evidence changed')
    out=new_output(output,[ctx,Path(r['job']),d.parent,n.parent,m.parent,regions.parent,*([variant.parent] if anatomy_variant is not None else [])]);dst=out/'observation.npz'
    np.savez_compressed(dst,image_sha256=h,K=K,depth=z,region=region,core=core,normals_camera=normals,region_namespace=namespace)
    report=dict(schema='sharp2.9e.observation/1',status='diagnostic_only',image=str(image),files=hashes,sha256=digest(dst),region_namespace=namespace,allowed_pixels=int(core.sum()),depth_mode=depth_mode,normal_source=normal_report,geometry_published=False)
    write_json(out/'report.json',report);return report


def prepare_rdf(context,rdf_dir,template,output,*,scale,alignment_note):
    """Replay exact native mesh. Only explicit positive similarity about camera origin.
    Canonical identity vertices use same scale, no inferred expression or topology.
    """
    ctx=Path(context).resolve(strict=True);r,image,K=load_context(ctx);h=digest(image)
    rdf=Path(rdf_dir).resolve(strict=True);template=Path(template).resolve(strict=True)
    require(type(scale) in (float,int) and np.isfinite(scale) and scale>0 and isinstance(alignment_note,str) and alignment_note.strip(),'explicit alignment scale and note required')
    seal=read_json(rdf/'complete.json');require(set(seal)=={'native_mesh.npz','native_parameters.npz'} and all(digest(rdf/k)==v for k,v in seal.items()),'RDF artifact seal mismatch')
    mesh=rdf/'native_mesh.npz';paths=[ctx/'context.json',image,mesh,rdf/'native_parameters.npz',rdf/'complete.json',template];hashes={str(p):digest(p) for p in paths}
    with np.load(mesh,allow_pickle=False) as a:
        require(str(a['source_rgb_sha256'].item())==h and tuple(a['image_hw'])==tuple(r['target_hw']),'RDF source mismatch')
        native_K=intrinsics(a['K']);require(np.allclose(native_K,K,rtol=1e-5,atol=.01),'RDF camera differs; rerun fixed FOV or qualify explicit camera alignment')
        vc,replay_report=replay(a['vertices'],a['faces'],native_K,a['world_to_camera'],a['native_pixels'],a['native_visible'])
        f=a['faces'];c=a['canonical_identity_vertices'];rep=json.loads(str(a['report_json'].item()))
    require(rep['schema']=='sharp2.rdf_native/1' and c.shape==vc.shape and np.isfinite(c).all(),'invalid native identity mesh')
    with np.load(template,allow_pickle=False) as a:
        require(str(a['flame_assets_sha256'].item())==rep['resources']['flame_assets'],'template assets digest mismatch')
        cf=a['faces'];uv=a['corner_uv'];fr=a['face_region'];fa=a['face_allowed'];namespace=str(a['region_namespace'].item())
    top=match(cf,uv,f,vertex_count=len(vc));require(np.all(top['winding']>0),'reversed template winding')
    require(fr.shape==fa.shape==(len(cf),) and fr.dtype.kind in 'iu' and fa.dtype==bool and fa.any() and bool(namespace),'invalid template regions')
    require(all(digest(p)==sha for p,sha in hashes.items()),'source changed')
    out=new_output(output,[ctx,Path(r['job']),rdf,template.parent]);dst=out/'mesh.npz'
    np.savez_compressed(dst,image_sha256=h,K=K,vertices_camera=vc*scale,faces_camera=f,face_region=fr[top['reference_face']],face_allowed=fa[top['reference_face']],canonical_vertices=c*scale,canonical_faces=cf,canonical_corner_uv=uv,region_namespace=namespace)
    report=dict(schema='sharp2.9e.rdf_aligned/1',status='diagnostic_only',sha256=digest(dst),files=hashes,scale=scale,alignment_note=alignment_note,camera_replay=replay_report,region_namespace=namespace,topology=top['report'],independent_scale_validated=False,geometry_published=False)
    write_json(out/'report.json',report);return report


def scale_candidate(observation, mesh, output, *, max_pixels=250000, tile=12, min_samples=64):
    """Uniform scale about camera origin, fit on spatial tiles, check disjoint tiles.
    Operates on an already replayed/aligned camera mesh. No fitted mesh is written.
    """
    from camera_contract import resize_crop
    from mhr_evidence import raster_envelope
    from photo_uv import strict_sample,_taps
    obs=Path(observation).resolve(strict=True);mesh=Path(mesh).resolve(strict=True);hashes={str(p):digest(p) for p in (obs,mesh)}
    require(type(max_pixels)==int and 1024<=max_pixels<=1_000_000 and type(tile)==int and tile>=4 and type(min_samples)==int and min_samples>=16,'invalid scale diagnostic budget')
    with np.load(obs,allow_pickle=False) as a:
        hsh=str(a['image_sha256'].item());ns=str(a['region_namespace'].item());K=intrinsics(a['K']);z=a['depth'];core=a['core'];region=a['region']
    require(z.ndim==2 and core.shape==region.shape==z.shape and core.dtype==bool and region.dtype.kind in 'iu','invalid observation arrays')
    with np.load(mesh,allow_pickle=False) as a:
        require(str(a['image_sha256'].item())==hsh and str(a['region_namespace'].item())==ns and np.allclose(intrinsics(a['K']),K,rtol=0,atol=1e-8),'scale candidate camera/region mismatch')
        v=a['vertices_camera'];f=a['faces_camera']
    h,w=z.shape;ratio=min(1.,np.sqrt(max_pixels/(h*w)));hh,ww=max(1,int(h*ratio)),max(1,int(w*ratio));K2=resize_crop(K,ww/w,hh/h)
    front,_=raster_envelope(v,f,K2,(hh,ww));yy,xx=np.indices((hh,ww));uv=np.stack(((xx+.5)*w/ww-.5,(yy+.5)*h/hh-.5),axis=-1)
    ref,ok=strict_sample(z,core,uv,inverse_depth=True);x,y,weights,inside=_taps(uv,z.shape);lab=region[y[...,0],x[...,0]]
    ok &= inside & np.all((weights==0)|(region[y,x]==lab[...,None]),axis=-1) & np.isfinite(front)&(front>0)
    fit=ok&(((xx//tile+yy//tile)%2)==0);hold=ok&~fit
    require(int(fit.sum())>=min_samples and int(hold.sum())>=min_samples,'insufficient disjoint scale support')
    d=np.zeros_like(front,dtype=float);d[ok]=np.log(ref[ok])-np.log(front[ok]);offset=float(np.median(d[fit]));scale=float(np.exp(offset))
    require(np.isfinite(scale) and scale>0,'invalid fitted scale')
    def errors(mask):
        e=d[mask]-offset
        return dict(samples=int(mask.sum()),median_abs_log=float(np.median(abs(e))),p95_abs_log=float(np.quantile(abs(e),.95)),median_signed_log=float(np.median(e)))
    fit_stats=errors(fit);hold_stats=errors(hold);regions={str(int(k)):errors(hold&(lab==k)) for k in np.unique(lab[hold])}
    require(all(digest(p)==sha for p,sha in hashes.items()),'scale inputs changed')
    dest=Path(output).resolve();require(not dest.exists() and dest not in (obs,mesh),'new scale report required')
    report=dict(schema='sharp2.9e.scale_candidate/1',status='diagnostic_only',additional_uniform_scale=scale,fit=fit_stats,heldout_spatial_tiles=hold_stats,heldout_regions=regions,grid_hw=[hh,ww],input_sha256=hashes,metric_validated=False,geometry_published=False,
        note='Same-image held-out tiles, not independent view or anatomy ground truth. Fit changes only uniform scale; does not resolve pose, expression, wrong camera, clothing or hair. No automatic application; review regional residuals.')
    write_json(dest,report);return report


def create_manifest(context,observation,mesh,output,*,geometry,depth_tol,alignment,units):
    """Select only a hashed metric_local PLY or the sealed native reference.
    Source PLY remains immutable; HD context already checks native/processed rays.
    """
    ctx=Path(context).resolve(strict=True);r,image,K=load_context(ctx);job=Path(r['job']).resolve(strict=True);frame=r['frame']
    from native_reference import verify
    nr=verify(job,frame)
    # Ensure sealed job and context still refer to exact same files, not a stale context.
    require(all(digest(p)==sha for p,sha in r['source_sha256'].items()),'stale HD context')
    if geometry=='native':ply=job/'native_reference'/f'{frame}.ply'
    elif geometry=='metric':
        local=read_json(job/'metric_local.json');rows=[v for v in local['views'] if Path(v['ply']).stem==frame]
        require(len(rows)==1 and float(local['metric_scale'])==1.,'expected single unscaled metric-local row')
        row=rows[0];require(set(row['sha256'])=={'ply','image','depth'},'incomplete metric row seal');require(all((job/row[k]).resolve().is_relative_to(job) for k in ('ply','image','depth')),'metric artifact outside producer');verify_metric_row(row,job)
        require((job/row['image']).resolve()==(job/'cache'/f'{frame}.png').resolve(),'metric source RGB mismatch')
        require(np.allclose(intrinsics(row['intrinsics']),intrinsics(nr['focal_px'],nr['image_hw']),rtol=1e-8,atol=1e-6),'metric PLY camera mismatch');ply=(job/row['ply']).resolve(strict=True)
    else:raise ValueError('unknown source geometry')
    obs=Path(observation).resolve(strict=True);mesh=Path(mesh).resolve(strict=True);h=digest(image)
    namespaces=[]
    for p in (obs,mesh):
        with np.load(p,allow_pickle=False) as a:
            require(str(a['image_sha256'].item())==h and np.allclose(intrinsics(a['K']),K,rtol=0,atol=1e-8),'binding evidence does not belong to HD context');namespaces.append(str(a['region_namespace'].item()))
    require(namespaces[0]==namespaces[1] and bool(namespaces[0]),'different semantic namespaces')
    require(type(depth_tol) in (int,float) and np.isfinite(depth_tol) and depth_tol>0 and bool(alignment.strip()) and bool(units.strip()),'explicit units, tolerance and alignment note required')
    dest=Path(output).resolve();require(not dest.exists() and not dest.is_relative_to(ctx) and not dest.is_relative_to(job),'new independent manifest required')
    paths=dict(image=image,ply=ply,observation=obs,mesh=mesh)
    spec=dict(schema='sharp2.9e.real_binding/1',coordinate_frame='x_right_y_down_z_forward',pixel_centers='integer',absolute_depth_tol=depth_tol,region_namespace=namespaces[0],provenance=dict(alignment=alignment,units=units,control_points='operator qualified same template/control-point order',semantic_regions=namespaces[0],source_geometry=f'sealed {geometry} PLY from {job}'),files={k:{'path':str(p),'sha256':digest(p)} for k,p in paths.items()})
    write_json(dest,spec);return spec


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    o=sub.add_parser('observation');o.add_argument('context');o.add_argument('--depth',required=True);o.add_argument('--normals',required=True);o.add_argument('--mask',required=True);o.add_argument('--regions',required=True);o.add_argument('--output',required=True);o.add_argument('--anatomy-variant');o.add_argument('--depth-mode',choices=('dp2','sapiens','hybrid'),default='dp2')
    m=sub.add_parser('mesh-rdf');m.add_argument('context');m.add_argument('rdf_dir');m.add_argument('--template',required=True);m.add_argument('--output',required=True);m.add_argument('--scale',required=True,type=float);m.add_argument('--alignment-note',required=True)
    sc=sub.add_parser('scale-report');sc.add_argument('--observation',required=True);sc.add_argument('--mesh',required=True);sc.add_argument('--output',required=True);sc.add_argument('--max-pixels',type=int,default=250000)
    a=sub.add_parser('manifest');a.add_argument('context');a.add_argument('--observation',required=True);a.add_argument('--mesh',required=True);a.add_argument('--output',required=True);a.add_argument('--geometry',choices=('native','metric'),required=True);a.add_argument('--depth-tol',type=float,required=True);a.add_argument('--alignment',required=True);a.add_argument('--units',required=True)
    args=p.parse_args()
    if args.command=='observation':r=pack_observation(args.context,args.depth,args.normals,args.mask,args.regions,args.output,anatomy_variant=args.anatomy_variant,depth_mode=args.depth_mode)
    elif args.command=='mesh-rdf':r=prepare_rdf(args.context,args.rdf_dir,args.template,args.output,scale=args.scale,alignment_note=args.alignment_note)
    elif args.command=='scale-report':r=scale_candidate(args.observation,args.mesh,args.output,max_pixels=args.max_pixels)
    else:r=create_manifest(args.context,args.observation,args.mesh,args.output,geometry=args.geometry,depth_tol=args.depth_tol,alignment=args.alignment,units=args.units)
    print(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))

if __name__=='__main__':main()

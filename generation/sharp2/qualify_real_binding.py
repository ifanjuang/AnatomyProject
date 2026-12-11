"""9E real-data pilot: inventory, sealed observation/mesh binding, four-mode A/B.
No neural fitting, topology inference, identity matching, or asset replacement.
All geometry is in the declared source camera / canonical coordinate conventions.
"""
import argparse
import json
import os
from pathlib import Path
import zipfile
import numpy as np
from scipy.spatial.transform import Rotation
from camera import focal_metadata
from camera_contract import intrinsics
from canonical_topology import match
from metric_integrity import digest
from photo_uv import project, strict_sample, _taps
from ply_audit import read_vertices, REQUIRED
from qualify_canonical_binding import qualify

MODES = {'A0_legacy': {}, 'A1_strict': {'strict_footprint': True},
         'B1_planar': {'multiface': True}, 'B2_curved': {'multiface': True, 'multiface_curved': True}}
MESH = ('vertices_camera','faces_camera','face_region','face_allowed','canonical_vertices','canonical_faces','canonical_corner_uv')
FIELDS = ('sample_points','means','covariance','normals','point_region','point_allowed','K',*MESH)
IMAGE_EXT = {'.jpg','.jpeg','.png','.tif','.tiff','.webp','.bmp','.heic'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def write_json(p, data):
    with Path(p).open('x',encoding='utf-8') as f:
        json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write('\n')


def new_output(out, protected):
    out=Path(out).resolve()
    require(not out.exists() and all(not out.is_relative_to(Path(p).resolve()) for p in protected),'new independent output required')
    out.mkdir(parents=True,exist_ok=False)
    return out


def walk(root, errors):
    """Never recurse into directory links/junctions, report missing roots and I/O errors."""
    root=Path(root)
    if not root.is_dir():
        errors.append({'path':str(root),'error':'missing root'});return
    def onerror(e): errors.append({'path':str(e.filename),'error':str(e)})
    for folder, dirs, names in os.walk(root,followlinks=False,onerror=onerror):
        folder=Path(folder)
        dirs[:]=sorted(d for d in dirs if d not in {'.git','__pycache__','.pytest_cache'} and not d.startswith('.sharp2-worker') and not (folder/d).is_symlink() and not getattr(os.path,'isjunction',lambda _:False)(folder/d))
        for name in sorted(names):
            p=folder/name
            if not p.is_symlink(): yield p


def inventory(groups, roots, out, *, tool_roots=()):
    """One independent camera per image; folder membership is operator supplied, not identity proof."""
    out=new_output(out,[p for ps in groups.values() for p in ps if Path(p).is_dir()])
    errors=[]; rows=[]; seen={}; group_seen={}; candidates=[]; jobs=[]; scanned={}; models=[]
    for group,paths in groups.items():
        require(group and all(c.isalnum() or c in '-_' for c in group),'invalid group name')
        i=0
        for path in paths:
            path=Path(path)
            if not path.exists(): errors.append({'path':str(path),'error':'missing input'});continue
            files=walk(path,errors) if path.is_dir() else [path]
            for p in files:
                if p.suffix.lower() not in IMAGE_EXT:continue
                try:
                    p=p.resolve(strict=True);h=digest(p); meta=focal_metadata(p)
                    i+=1;vid=f'{group}_{i:03d}';duplicate=group_seen.get((group,h));other=seen.get(h)
                    if not duplicate: group_seen[group,h]=vid
                    if not other: seen[h]=vid
                    rows.append(dict(id=vid,group=group,image=str(p),sha256=h,metadata=meta,duplicate_of=duplicate,also_seen_as=other,
                                     role='unassigned',camera_policy='crop',ignore_focal_metadata=True))
                except Exception as e: errors.append({'path':str(p),'error':str(e)})
    by_path={}
    for v in rows:by_path.setdefault(os.path.normcase(str(Path(v['image']).resolve())),[]).append(v['id'])
    visited=set()
    for root in roots:
        root=Path(root).resolve(); count={'files':0,'npz':0,'jobs':0};scanned[str(root)]=count
        for p in walk(root,errors):
            if p.is_relative_to(out):continue
            key=os.path.normcase(str(p.resolve()))
            if key in visited:continue
            visited.add(key);count['files']+=1
            try:
                if p.name=='animation.json':
                    count['jobs']+=1; a=read_json(p)
                    source=a.get('source'); vid=by_path.get(os.path.normcase(str(Path(source).resolve()))) if isinstance(source,str) else None
                    if vid:
                        frames=a.get('frames',[]); frame=frames[0].get('name') if len(frames)==1 else None
                        job=p.parent; jobs.append(dict(views=vid,path=str(job),frame=frame,kind=a.get('kind'),
                            native_reference=bool(frame and (job/'native_reference'/f'{frame}.json').is_file()),
                            cache_seal=(job/'cache'/'complete.json').is_file(),metric_manifest=(job/'metric_artifacts').is_dir(),association='path_candidate_not_seal_verified'))
                elif p.suffix.lower()=='.npz':
                    count['npz']+=1
                    with zipfile.ZipFile(p) as z: keys={s[:-4] for s in z.namelist() if s.endswith('.npy')}
                    if keys&{'depth','vertices','faces','vertices_camera','canonical_vertices','point_region','region','regions','K','uv','normals_camera','means','sample_points','focallength_px'}:
                        candidates.append(dict(path=str(p),keys=sorted(keys),binding_complete=set(FIELDS)<=keys))
                elif p.name=='report.json':
                    # Only inspect likely diagnostic output folders, not arbitrary JSON payloads.
                    if (p.parent/'photo_uv.npz').is_file() and (p.parent/'support.npz').is_file():
                        r=read_json(p);candidates.append(dict(path=str(p.parent),schema=r.get('schema'),status=r.get('status'),kind='photo_uv_candidate'))
                elif p.name=='context.json' and (p.parent/'rgb.png').is_file():
                    r=read_json(p);candidates.append(dict(path=str(p.parent),schema=r.get('schema'),job=r.get('job'),kind='hd_context_candidate'))
            except Exception as e:errors.append({'path':str(p),'error':str(e)})
    for root in tool_roots:
        root=Path(root)
        if not root.is_dir():continue
        for p in [root,*[x for x in root.iterdir() if x.is_dir()]]:
            markers=[m for m in ('fit_single_image.py','scripts/network_inference.py','sam_3d_body','sapiens','flame_assets.npz') if (p/m).exists()]
            if markers:
                py=[str(p/x) for x in ('.venv/Scripts/python.exe','venv/Scripts/python.exe','.venv/bin/python') if (p/x).is_file()]
                models.append(dict(path=str(p),markers=markers,python_candidates=py,qualified=False))
    for group in groups:
        cases=[{k:v[k] for k in ('id','image','camera_policy','ignore_focal_metadata')} for v in rows if v['group']==group and not v['duplicate_of']]
        if cases:write_json(out/f'cases-{group}.json',cases)
    report=dict(schema='sharp2.9e.inventory/1',views=rows,roots=scanned,jobs=jobs,candidates=candidates,model_candidates=models,errors=errors,
                group_membership='operator folders; verify same subject and choose primary/fit/holdout before any multi-photo fit',
                camera_policy='DP2 auto focal candidate for each photo; no EXIF trusted automatically, review and lock each camera',F_ready=False)
    write_json(out/'inventory.json',report)
    return report


def inputs(manifest):
    spec=read_json(manifest);base=Path(manifest).resolve().parent
    require(spec.get('schema')=='sharp2.9e.real_binding/1','invalid manifest schema')
    require(spec.get('coordinate_frame')=='x_right_y_down_z_forward' and spec.get('pixel_centers')=='integer','unsupported camera convention')
    require(isinstance(spec.get('provenance'),dict) and all(isinstance(spec['provenance'].get(k),str) and spec['provenance'][k].strip() for k in ('alignment','control_points','semantic_regions','source_geometry','units')),'explicit provenance required')
    require(isinstance(spec.get('region_namespace'),str) and spec['region_namespace'].strip(),'explicit semantic namespace required')
    require(set(spec.get('files',{}))=={'image','ply','observation','mesh'},'exact source files required')
    paths={k:(base/v['path']).resolve(strict=True) for k,v in spec['files'].items()}
    hashes={k:digest(p) for k,p in paths.items()}
    require(all(hashes[k]==spec['files'][k]['sha256'] for k in paths),'source digest mismatch')
    tol=spec.get('absolute_depth_tol')
    require(type(tol) in (float,int) and np.isfinite(tol) and tol>0,'explicit positive absolute depth tolerance in common units required')
    return spec,paths,hashes


def footprint_ok(p,C,K,depth,region,core,r,sigma=3.5):
    # Conservative perspective bound: enclose the 3-D ellipsoid in its XYZ box,
    # project all 8 corners. Every pixel tap of the rectangle must be supported.
    delta=sigma*np.sqrt(np.diag(C)); signs=np.array([[a,b,c] for a in (-1,1) for b in (-1,1) for c in (-1,1)])
    corners=p+signs*delta
    if np.any(corners[:,2]<=1e-5):return False
    uv=project(corners,K);lo=np.floor(uv.min(0));hi=np.ceil(uv.max(0));h,w=core.shape
    if np.any(lo<0) or hi[0]>=w or hi[1]>=h:return False
    x0,y0=lo.astype(int);x1,y1=hi.astype(int)+1
    sl=np.s_[y0:y1,x0:x1]; z=depth[sl]
    return bool(np.all(core[sl]&(region[sl]==r)&np.isfinite(z)&(z>0)) and z.max()<=1.035*z.min())


def select_rows(ids, labels, budget):
    """Deterministic stratification; allocate each nonempty region a share, never duplicate rows."""
    regions=np.unique(labels); require(len(regions)<=budget,'sample budget smaller than region count')
    pools=[ids[labels==r] for r in regions]; sizes=np.array([len(p) for p in pools]); quota=np.ones(len(pools),int)
    left=min(budget,len(ids))-len(pools)
    # Balanced allocation then use each region's source-row order across its extent.
    while left:
        active=np.flatnonzero(quota<sizes)
        step=max(1,left//len(active)); add=np.minimum(sizes[active]-quota[active],step)
        for j,n in zip(active,add):
            n=min(int(n),left);quota[j]+=n;left-=n
            if not left:break
    return np.sort(np.concatenate([p[np.linspace(0,len(p)-1,q,dtype=int)] for p,q in zip(pools,quota)]))


def build(manifest, max_points=4096):
    spec,paths,hashes=inputs(manifest); tol=spec['absolute_depth_tol']
    require(type(max_points)==int and 1<=max_points<=100000,'invalid pilot point budget')
    from PIL import Image
    with Image.open(paths['image']) as im: hw=(im.height,im.width)
    with np.load(paths['observation'],allow_pickle=False) as d:
        require(str(d['image_sha256'].item())==hashes['image'],'observation image mismatch')
        require(str(d['region_namespace'].item())==spec['region_namespace'],'observation semantic namespace mismatch')
        K=intrinsics(d['K']);depth=d['depth'];region=d['region'];core=d['core'];normal=d['normals_camera']
    require(depth.shape==region.shape==core.shape==hw and normal.shape==(*hw,3),'observation grid mismatch')
    require(core.dtype==bool and region.dtype.kind in 'iu' and depth.dtype.kind=='f' and normal.dtype.kind=='f','invalid observation types')
    core=core&(region>=0)&np.isfinite(depth)&(depth>0)&np.isfinite(normal).all(-1)&(np.linalg.norm(normal,axis=-1)>.5)
    require(core.any(),'no observed semantic support')
    with np.load(paths['mesh'],allow_pickle=False) as d:
        require(str(d['image_sha256'].item())==hashes['image'] and np.allclose(intrinsics(d['K']),K,rtol=0,atol=1e-8),'mesh camera/image mismatch')
        require(str(d['region_namespace'].item())==spec['region_namespace'],'mesh semantic namespace mismatch')
        mesh={k:d[k] for k in MESH}
    v,f,c=mesh['vertices_camera'],mesh['faces_camera'],mesh['canonical_vertices']
    require(v.ndim==2 and v.shape[1]==3 and c.shape==v.shape and np.isfinite(v).all() and np.isfinite(c).all() and np.all(v[:,2]>1e-5),'invalid explicit aligned mesh')
    top=match(mesh['canonical_faces'],mesh['canonical_corner_uv'],f,vertex_count=len(v));require(np.all(top['winding']>0),'reversed winding')
    require(mesh['face_region'].shape==mesh['face_allowed'].shape==(len(f),) and mesh['face_region'].dtype.kind in 'iu' and mesh['face_allowed'].dtype==bool and mesh['face_allowed'].any(),'invalid mesh regions')
    # Existing exact ray oracle budget. Report sample limits, never imply full-HD coverage.
    budget=min(max_points,20_000_000//len(f));require(budget>0,'mesh exceeds CPU pilot budget')
    vertices,header=read_vertices(paths['ply']);require(set(REQUIRED)<=set(vertices.dtype.names) and header['exact_length_checked'],'unsupported Gaussian PLY layout')
    # Search all rows in bounded blocks; retain only potential source rows and their region.
    ids=[];labels=[]
    def xyz(a):return np.column_stack([a[k] for k in ('x','y','z')]).astype(float)
    for start in range(0,len(vertices),65536):
        p=xyz(vertices[start:start+65536]);uv=project(p,K);z,ok=strict_sample(depth,core,uv,inverse_depth=True)
        x,y,w,inside=_taps(uv,hw) # first active tap, not necessarily floor pixel
        first=np.argmax(w>0,axis=1); lab=region[y[np.arange(len(p)),first],x[np.arange(len(p)),first]]
        ok &= inside & np.all((w==0)|(region[y,x]==lab[:,None]),axis=1)&np.isfinite(p).all(1)&(p[:,2]>0)&(np.abs(p[:,2]-z)<=tol)
        ids.append(start+np.flatnonzero(ok));labels.append(lab[ok])
    ids=np.concatenate(ids);labels=np.concatenate(labels);require(len(ids)>0,'no rows close to supported observation')
    selected=select_rows(ids,labels,budget); p=xyz(vertices[selected]);uv=project(p,K)
    q=np.column_stack([vertices[k][selected] for k in ('rot_0','rot_1','rot_2','rot_3')]).astype(float)
    log_s=np.column_stack([vertices[k][selected] for k in ('scale_0','scale_1','scale_2')]).astype(float)
    require(np.isfinite(q).all() and np.all(np.abs(np.linalg.norm(q,axis=1)-1)<.01) and np.isfinite(log_s).all() and np.all(np.abs(log_s)<80),'invalid Gaussian encoding')
    R=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix();s=np.exp(log_s);C=(R*s[:,None,:]**2)@R.transpose(0,2,1)
    z,ok=strict_sample(depth,core,uv,inverse_depth=True);n,nok=strict_sample(normal,core,uv);nl=np.linalg.norm(n,axis=1)
    n=np.divide(n,nl[:,None],out=np.zeros_like(n),where=nl[:,None]>1e-8)
    x,y,w,_=_taps(uv,hw);first=np.argmax(w>0,axis=1);r=region[y[np.arange(len(p)),first],x[np.arange(len(p)),first]]
    allowed=ok&nok&(nl>.5)&np.array([footprint_ok(pp,cc,K,depth,region,core,rr) for pp,cc,rr in zip(p,C,r)])
    samples=(np.column_stack([uv,np.ones(len(uv))])@np.linalg.inv(K).T)*z[:,None]
    # Transport validates finite arrays globally; all rejected normals remain unchanged.
    require(np.isfinite(samples).all() and np.isfinite(C).all() and np.isfinite(n).all(),'invalid sampled evidence')
    require(allowed.any(),'no rows survive conservative observed footprint guard')
    total=len(vertices);del vertices
    require(all(digest(paths[k])==h for k,h in hashes.items()),'source changed during binding')
    arrays=dict(sample_points=samples,means=p,covariance=C,normals=n,point_region=r,point_allowed=allowed,K=K,**mesh)
    report=dict(schema='sharp2.9e.real_binding_pilot/1',input_sha256=hashes,source_rows=total,observation_candidates=len(ids),sampled_rows=len(p),allowed_rows=int(allowed.sum()),oracle_budget=budget,faces=len(f),absolute_depth_tol=tol,
        sampling='balanced semantic regions; deterministic source-row subsample; conservative projected XYZ box',region_namespace=spec['region_namespace'],provenance=spec['provenance'],anatomical_correspondence_verified=False,geometry_published=False)
    return arrays,selected,report


def run_binding(manifest, output, max_points=4096):
    manifest=Path(manifest).resolve(strict=True);mh=digest(manifest);spec,paths,hashes=inputs(manifest)
    out=new_output(output,[p.parent for p in paths.values()]+[Path(__file__).parent]);report={'status':'running','F_ready':False,'real_anatomy_validated':False}
    try:
        a,rows,report0=build(manifest,max_points);report.update(report0)
        with (out/'binding.npz').open('xb') as f:np.savez_compressed(f,**a,ply_source_row=rows)
        reports={};masks={}; baseline=None
        for name,flags in MODES.items():
            data,r=qualify(**a,absolute_depth_tol=spec['absolute_depth_tol'],**flags);mask=data['accepted'];masks[name]=mask
            require(not np.any(mask&~a['point_allowed']),'protected row admitted')
            for dest,src in (('canonical_means','means'),('canonical_covariance','covariance'),('canonical_normals','normals')):
                require(np.array_equal(data[dest][~mask],a[src][~mask]),'rejected row changed')
            require(np.array_equal(data['source_row'],np.arange(len(rows))),'local row order changed')
            if baseline is None:baseline=data
            else:
                require(not np.any(mask&~baseline['accepted']),'mode exceeds legacy admission')
                for key in ('canonical_means','canonical_covariance','canonical_normals','uv1','uv1_covariance'):
                    require(np.allclose(data[key][mask],baseline[key][mask],rtol=1e-8,atol=1e-12),'shared transport changed')
            require(np.isfinite(data['uv1'][mask]).all() and np.isfinite(data['uv1_covariance'][mask]).all() and np.all(np.linalg.eigvalsh(data['canonical_covariance'][mask])>0),'invalid accepted output')
            with (out/f'{name}.npz').open('xb') as fp:np.savez_compressed(fp,**data,ply_source_row=rows,report_json=json.dumps(r,allow_nan=False))
            reports[name]=r
        require(len({r['registered'] for r in reports.values()})==1,'registration changed between modes')
        require(digest(manifest)==mh and all(digest(paths[k])==h for k,h in hashes.items()),'source changed during comparison')
        report.update(artifacts={p.name:digest(p) for p in out.glob('*.npz')},status='diagnostic_complete' if masks['A0_legacy'].any() else 'no_registered_transport',modes=reports,
            planar_gain=int(np.sum(masks['B1_planar']&~masks['A1_strict'])),curved_gain=int(np.sum(masks['B2_curved']&~masks['B1_planar'])),
            planar_loss=int(np.sum(masks['A1_strict']&~masks['B1_planar'])),curved_loss=int(np.sum(masks['B1_planar']&~masks['B2_curved'])),manifest_sha256=mh)
        return report
    except Exception as e:report.update(status='failed',error=str(e));raise
    finally:write_json(out/'comparison.json',report)


def compare_views(views, primary, holdout, output, *, group):
    """Compare sampled face coverage in a shared UV namespace; no view fusion.

    Different per-view canonical geometry is reported, not averaged or treated as
    ground truth. Held-out views are never counted in fitting coverage.
    """
    require(isinstance(group,str) and group.strip(),'operator-declared group required')
    ids=list(views);held=set(holdout)
    require(2<=len(ids)<=32 and primary in views and held<=set(ids) and primary not in held,'invalid view roles')
    if held:require(len(ids)-len(held)>=2,'need at least two fitting views with holdout')
    roots={key:Path(path).resolve(strict=True) for key,path in views.items()}
    require(len(set(roots.values()))==len(roots),'duplicate result directory')
    all_hashes={};rows={};reference=None;seen=set()
    for key in [primary,*[v for v in ids if v!=primary]]:
        root=roots[key];report_path=root/'comparison.json';r=read_json(report_path)
        require(r.get('schema')=='sharp2.9e.real_binding_pilot/1' and r.get('status')=='diagnostic_complete','incomplete view diagnostic')
        image=r['input_sha256']['image'];require(image not in seen,'duplicate observation image');seen.add(image)
        require(set(r['artifacts'])=={'binding.npz',*[name+'.npz' for name in MODES]},'incomplete mode seal')
        for name,h in r['artifacts'].items():require(digest(root/name)==h,'view artifact digest mismatch')
        all_hashes.update({str(root/name):h for name,h in r['artifacts'].items()});all_hashes[str(report_path)]=digest(report_path)
        with np.load(root/'binding.npz',allow_pickle=False) as d:
            cf=d['canonical_faces'];cv=d['canonical_vertices'];uv=d['canonical_corner_uv'];posed=d['faces_camera'];source_rows=d['ply_source_row'];allowed=d['point_allowed']
        if reference is None:reference=(cf,cv,uv,r['region_namespace'])
        rf,rv,ru,rns=reference
        require(r['region_namespace']==rns and cv.shape==rv.shape,'different view namespace')
        # Same vertex IDs are operator declared; compare exact chart after reindexing.
        t=match(rf,ru,cf,vertex_count=len(rv));require(np.all(t['winding']>0) and np.array_equal(t['corner_uv'],uv),'different canonical UV chart')
        srcmap=match(rf,ru,posed,vertex_count=len(rv));require(np.all(srcmap['winding']>0),'different posed face winding')
        rows[key]=dict(role='holdout' if key in held else 'primary' if key==primary else 'fit',
            canonical_geometry_exact=bool(np.array_equal(cv,rv)),modes={})
        for name in MODES:
            with np.load(root/(name+'.npz'),allow_pickle=False) as d:
                accepted=d['accepted'];face=d['source_face'];require(accepted.dtype==bool and accepted.shape==allowed.shape and not np.any(accepted&~allowed) and np.array_equal(d['ply_source_row'],source_rows),'invalid view row identity')
                require(face.shape==accepted.shape and np.all((face[accepted]>=0)&(face[accepted]<len(posed))),'invalid accepted face')
                counts=np.bincount(srcmap['reference_face'][face[accepted]],minlength=len(rf))
                rows[key]['modes'][name]=counts
    modes={}
    for name in MODES:
        cover={key:row['modes'][name]>0 for key,row in rows.items()};fit=[k for k in ids if k not in held]
        union=np.logical_or.reduce([cover[k] for k in fit]);base=cover[primary]
        modes[name]=dict(primary_faces=int(base.sum()),fitting_union_faces=int(union.sum()),additional_sampled_faces=int((union&~base).sum()),
            views={key:dict(role=rows[key]['role'],sampled_faces=int(cover[key].sum()),accepted_rows=int(rows[key]['modes'][name].sum()),overlap_primary_faces=int((cover[key]&base).sum()),overlap_fit_union_faces=int((cover[key]&union).sum()),canonical_geometry_exact=rows[key]['canonical_geometry_exact']) for key in ids})
    require(all(digest(p)==h for p,h in all_hashes.items()),'view inputs changed')
    out=Path(output).resolve();require(not out.exists() and not any(out.is_relative_to(p) for p in roots.values()),'new independent view report required')
    report=dict(schema='sharp2.9e.multiview_binding_diagnostic/1',status='diagnostic_complete',group=group,primary=primary,heldout=sorted(held),modes=modes,input_sha256=all_hashes,
        note='Sampled face coverage in same declared UV/control-point namespace, not texel coverage, correspondence accuracy, or novel-view fidelity. No fitting, identity matching or fusion.',F_ready=False,real_anatomy_validated=False,geometry_published=False)
    write_json(out,report);return report


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('inventory');s.add_argument('--group',nargs=2,action='append',required=True,metavar=('NAME','PATH'));s.add_argument('--scan',action='append',default=[]);s.add_argument('--tools',action='append',default=[]);s.add_argument('--output',required=True)
    b=sub.add_parser('bind');b.add_argument('manifest');b.add_argument('--output',required=True);b.add_argument('--max-points',type=int,default=4096)
    v=sub.add_parser('compare-views');v.add_argument('--group',required=True);v.add_argument('--primary',required=True);v.add_argument('--view',nargs=2,action='append',required=True,metavar=('ID','RESULT'));v.add_argument('--holdout',action='append',default=[]);v.add_argument('--output',required=True)
    a=p.parse_args()
    if a.command=='compare-views':
        require(len(dict(a.view))==len(a.view),'duplicate view ID');r=compare_views(dict(a.view),a.primary,a.holdout,a.output,group=a.group);print(json.dumps(r,indent=2,ensure_ascii=False));return 0
    if a.command=='inventory':
        groups={}
        for name,path in a.group:groups.setdefault(name,[]).append(Path(path))
        r=inventory(groups,a.scan,a.output,tool_roots=a.tools);print(json.dumps({k:r[k] for k in ('roots','errors','model_candidates')},indent=2,ensure_ascii=False));print('Views:',len(r['views']),'Jobs:',len(r['jobs']),'Candidates:',len(r['candidates']))
    else:
        r=run_binding(a.manifest,a.output,a.max_points);print(json.dumps(r,indent=2,ensure_ascii=False));return 0 if r['status']=='diagnostic_complete' else 1
    return 0

if __name__=='__main__':raise SystemExit(main())

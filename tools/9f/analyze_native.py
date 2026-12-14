"""Read-only native candidate -> 9F diagnostics. No inference or PLY writes.

Supports original subject-only SAPIENS/DP2 exports from qualify_native_surfaces.
The report and its local inputs must be trusted; hashes prove bytes, not truth.
CPU resolution by default; optional CUDA color attribution on an explicit crop.
"""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'generation/sharp2'))
sys.path.insert(0,str(ROOT/'tools/9e'))
# Reuse the audited 9E loader without changing its code or original outputs.
from compare_native_surfaces import load_candidate, require, read, stats
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from hd_context import load as load_context
from camera_contract import intrinsics, resize_crop
from gaussian_resolution import analyze, couple_frequency
from enhanced_ply import to_linear

NAMES=('sapiens_native','dp2_native')


def load_inputs(native_report, variant, max_rows):
    path=Path(native_report).resolve(strict=True)
    require(variant in NAMES,'only original subject-native SAPIENS/DP2 supported')
    r=read(path)
    require(r['schema']=='sharp2.native_surface_candidates/1' and
            r['status']=='diagnostic_complete' and r['domain']=='subject',
            'completed subject-native report required')
    hw=tuple(r['grid_hw']); stride=r['stride']
    require(len(hw)==2 and all(type(v) is int and v>0 for v in hw) and
            hw[0]*hw[1]<=16_000_000 and type(stride) is int and stride>=1,
            'invalid grid or stride')
    meta=r['variants'][variant]
    require(type(max_rows) is int and 1<=max_rows<=2_000_000 and
            type(meta['gaussians']) is int and 1<=meta['gaussians']<=max_rows,
            'candidate exceeds row budget')
    seals={path:digest(path)}
    def track(p,expected):
        p=Path(p).resolve(strict=True)
        require(digest(p)==expected and seals.get(p,expected)==expected,
                'input seal mismatch')
        seals[p]=expected
        return p
    batches={}
    for name,sha in r['input_sha256'].items():
        p=track(name,sha)
        if p.suffix.lower()!='.json':continue
        obj=read(p)
        if obj.get('schema')=='sharp2.9e.pointmap_batch/1': kind='point'
        elif obj.get('schema')=='sharp2.9e.evidence_batch/1' and obj.get('stage') in ('dp2','mask'):
            kind=obj['stage']; require(obj.get('execute') is True,'unexecuted batch')
        else:continue
        require(kind not in batches,'ambiguous input batch')
        batches[kind]=obj
    provider='point' if variant=='sapiens_native' else 'dp2'
    require(provider in batches and ('point' in batches or 'mask' in batches),
            'missing provider or subject mask evidence')
    rows={kind:obj['cases'][r['case']] for kind,obj in batches.items()}
    ctx=Path(rows[provider]['context']).resolve(strict=True)
    context,image,Kref=load_context(ctx)
    image=image.resolve(strict=True)
    ch=digest(ctx/'context.json'); ih=digest(image)
    require(seals.get((ctx/'context.json').resolve())==ch and seals.get(image)==ih
            and tuple(context['target_hw'])==hw,'context not sealed by native export')
    for name,sha in context.get('source_sha256',{}).items():track(name,sha)
    artifacts={}
    for kind,row in rows.items():
        p=Path(row['artifact']).resolve(strict=True)
        require(Path(row['context']).resolve()==ctx and row['returncode']==0 and
                seals.get(p)==row['artifact_sha256'],'source batch mismatch')
        if kind=='point':
            require(row['context_sha256']==ch,'pointmap context mismatch')
        else:
            report=(p.parent/'report.json').resolve(strict=True)
            rr=read(report)
            require(row['status']=='evidence_ready' and seals.get(report)==digest(report) and
                    rr==row['report'] and rr['schema']=='sharp2.hd_evidence/1' and
                    rr['mode']==kind and rr['artifact_sha256']==seals[p] and
                    rr['rgb_sha256']==ih and rr['context_sha256']==ch and
                    tuple(rr['target_hw'])==hw,'HD evidence mismatch')
        artifacts[kind]=p
    alpha=None
    for kind in ('point','mask'):
        if kind not in artifacts:continue
        with np.load(artifacts[kind],allow_pickle=False) as a:
            require(str(a['image_sha256'].item())==ih,'mask image mismatch')
            if kind=='point':
                require(str(a['mask_sha256'].item())==rows[kind]['mask_sha256'],
                        'pointmap mask mismatch')
            else:require(str(a['context_sha256'].item())==ch,'mask context mismatch')
            mask=a['alpha']
        require(mask.shape==hw and np.isfinite(mask).all() and
                ((mask>=0)&(mask<=1)).all(),'invalid mask')
        require(alpha is None or np.array_equal(alpha,mask),'conflicting masks')
        alpha=mask
    if provider=='point':
        raw=rows['point'].get('camera_report',{}).get('reprojection',{}).get('implicit_camera',{}).get('intrinsics')
        require(raw is not None and meta.get('footprint_K') is not None,
                'no native SAPIENS camera hypothesis; do not borrow DP2 K')
        K=intrinsics(raw)
        require(np.allclose(K,intrinsics(meta['footprint_K']),rtol=0,atol=1e-8),
                'SAPIENS camera mismatch')
    else:
        K=intrinsics(meta['reference_K'])
        require(np.allclose(K,Kref,rtol=0,atol=1e-8),'DP2 camera mismatch')
        with np.load(artifacts['dp2'],allow_pickle=False) as a:
            require(str(a['representation'].item())=='camera_z_m' and
                    str(a['image_sha256'].item())==ih and str(a['context_sha256'].item())==ch and
                    np.allclose(intrinsics(a['reference_intrinsics']),K,rtol=0,atol=1e-8),
                    'DP2 embedded camera mismatch')
    # Enforce a byte budget before the legacy detached PLY reader allocates.
    ply=(path.parent/variant/'surface.ply').resolve(strict=True)
    samples=(path.parent/variant/'samples.npz').resolve(strict=True)
    require(ply.is_relative_to(path.parent) and samples.is_relative_to(path.parent) and
            ply.stat().st_size<=max_rows*64+1_048_576 and
            samples.stat().st_size<=max_rows*64+1_048_576,'candidate file budget exceeded')
    data,hs=load_candidate(path.parent,variant,meta,hw,stride)
    for p,sha in hs.items():track(p,sha)
    with Image.open(image) as f: photo=np.array(f.convert('RGB'))
    x,y=data['uv'].T
    require((alpha[y,x]>.8).all() and
            np.allclose(data['srgb'],photo[y,x].astype(np.float32)/255,atol=1e-6,rtol=0),
            'native row mask/RGB mismatch')
    require(all(digest(p)==sha for p,sha in seals.items()),'input changed during read')
    protected=[ROOT,path.parent,ctx,Path(context['job']).resolve(),*[p.parent for p in seals]]
    return r,data,photo,alpha>.8,K,seals,protected


def crop_contract(hw,crop,K,max_pixels):
    h,w=hw
    require(type(max_pixels) is int and 1<=max_pixels<=1_000_000,'invalid crop budget')
    x,y,cw,ch=(0,0,w,h) if crop is None else crop
    require(all(type(v) is int for v in (x,y,cw,ch)) and x>=0 and y>=0 and
            cw>0 and ch>0 and x+cw<=w and y+ch<=h and cw*ch<=max_pixels,
            'explicit crop inside raster required (no implicit resize)')
    return (x,y,cw,ch),resize_crop(K,1.,1.,crop_x=x,crop_y=y)


def _cuda_frequency(data,photo,mask,K,mode):
    import torch
    from raster_backend import RasterBackend
    from frequency_evidence import analyze as frequency
    require(torch.cuda.is_available(),'existing CUDA worker required')
    require(K[0,1]==0,'gsplat skew not qualified')
    backend=RasterBackend()
    # Existing native source grid has integer centers. gsplat raster pixels
    # are half-integer: translate K once; keep diagnostic J in integer grid.
    rk=K.copy();rk[:2,2]+=.5
    def ten(a):return torch.as_tensor(np.ascontiguousarray(a),device='cuda',dtype=torch.float32)
    p,q,s,o,c=[ten(data[k]) for k in ('means','quats','scales','opacities','srgb')]
    c=ten(to_linear(data['srgb']))
    v=torch.eye(4,device='cuda')[None]; k=ten(rk)[None]
    h,w=mask.shape
    def render(colors):
        rgb,a,_=backend(p,q,s,o,colors,v,k,w,h,packed=True,
                        rasterize_mode=mode,render_mode='RGB')
        return rgb[0],a[0,...,0]
    torch.cuda.reset_peak_memory_stats()
    evidence=frequency(render,c,ten(to_linear(photo.astype(np.float32)/255)),
                       torch.as_tensor(np.ascontiguousarray(mask),device='cuda',dtype=torch.bool))
    torch.cuda.synchronize()
    return evidence,dict(backend=backend.capabilities(),mode=mode,packed=True,
                         raster_K=rk.tolist(),background='black',color_space='linear_rgb',
                         peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                         native_per_id_parity_verified=False)


def run(native_report,variant,output,*,crop=None,max_pixels=1_000_000,
        max_rows=2_000_000,render=False,mode='classic'):
    require(mode in ('classic','antialiased'),'unsupported raster mode')
    r,d,photo,mask,K,seals,protected=load_inputs(native_report,variant,max_rows)
    box,k=crop_contract(tuple(r['grid_hw']),crop,K,max_pixels)
    x,y,w,h=box; uv=d['uv']
    local=(uv[:,0]>=x)&(uv[:,0]<x+w)&(uv[:,1]>=y)&(uv[:,1]<y+h)
    ids=np.flatnonzero(local)
    require(len(ids)>0 and mask[y:y+h,x:x+w].any(),'empty subject crop')
    out=Path(output).resolve()
    require(not out.exists() and not any(out.is_relative_to(p) for p in protected),
            'fresh output outside all inputs and repository required')
    result=dict(schema='sharp2.9f.native_analysis/1',status='incomplete',
                variant=variant,case=r['case'],grid_hw=r['grid_hw'],crop_xywh=list(box),
                native_K=K.tolist(),evaluation_K=k.tolist(),input_rows=len(uv),
                selected_rows=len(ids),row_identity='original sealed PLY row index',
                selection='source UV inside crop; not rendered visibility',
                metric_validated=False,independent_view_validated=False,
                geometry_published=False,F_ready=False,frequency='not_requested',
                native_per_id_parity_verified=False)
    out.mkdir(parents=True,exist_ok=False)
    try:
        g=analyze(d['means'][ids],d['scales'][ids],d['quats'][ids],d['normal'][ids],
                  k,raster_hw=(h,w),max_rows=max_rows)
        arrays={'source_row':ids,'source_uv':uv[ids]}
        arrays.update({a:b for a,b in g.items() if isinstance(b,np.ndarray) and a!='K'})
        result['resolution']={a:stats(b[np.isfinite(b)]) for a,b in arrays.items()
                              if a in ('projected_sigma_px','normal_sigma_units','tangent_section_sigma_units','tangent_sampling_px_per_unit')}
        result['projection_resolved_rows']=int(g['projection_resolved'].sum())
        result['sampling_resolved_rows']=int(g['sampling_resolved'].sum())
        if render:
            # Render ALL native rows, including centers outside the crop.
            # Only output selected UV rows; no artificial visibility from culling.
            ev,info=_cuda_frequency(d,photo[y:y+h,x:x+w],mask[y:y+h,x:x+w],k,mode)
            result['frequency']=ev['status'];result['render']=info
            result['bands']=[]
            for j,b in enumerate(ev['bands']):
                sub={a:(np.asarray(v)[ids] if a in ('visible_mass','supported','target_tensor','render_tensor','residual_tensor','positive_trace_gap') else v)
                     for a,v in b.items()}
                local_ev=dict(ev,rows=len(ids),bands=[sub])
                c=couple_frequency(g,local_ev)
                tag='r'+str(b['radius_px'])+'_'
                arrays.update({tag+a:v for a,v in sub.items() if isinstance(v,np.ndarray)})
                arrays.update({tag+a:v for a,v in c.items() if isinstance(v,np.ndarray) and a!='supported'})
                arrays[tag+'coupled_supported']=c['supported']
                result['bands'].append(dict(radius_px=b['radius_px'],valid_pixels=b['valid_pixels'],
                                            selected_supported_rows=int(sub['supported'].sum()),
                                            selected_coupled_rows=int(c['supported'].sum())))
        require(all(digest(p)==sha for p,sha in seals.items()),'input changed during analysis')
        np.savez_compressed(out/'diagnostics.npz',**arrays)
        result['diagnostics_sha256']=digest(out/'diagnostics.npz')
        result['status']='diagnostic_complete'
    except BaseException:
        result['status']='blocked';raise
    finally:
        result['input_sha256']={str(p):sha for p,sha in seals.items()}
        atomic_manifest(out/'report.json',result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--native-report',required=True)
    p.add_argument('--variant',required=True,choices=NAMES)
    p.add_argument('--output',required=True)
    p.add_argument('--crop',type=int,nargs=4,metavar=('X','Y','W','H'))
    p.add_argument('--max-pixels',type=int,default=1_000_000)
    p.add_argument('--max-rows',type=int,default=2_000_000)
    p.add_argument('--render',action='store_true')
    p.add_argument('--mode',choices=('classic','antialiased'),default='classic')
    a=p.parse_args()
    print(json.dumps(run(**vars(a)),indent=2,allow_nan=False))

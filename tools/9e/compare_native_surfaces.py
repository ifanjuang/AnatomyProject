"""Read-only comparison of the actual exported native Gaussian candidates.

CPU diagnostics first. Optional CUDA orthographic comparison uses the already
reviewed V3.2 renderer and a sealed translation/scale hypothesis, camera only.
No inference, new PLY, fit, smoothing, geometry promotion or 9F.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import numpy as np
from scipy.special import expit
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'generation/sharp2'))
from camera_contract import intrinsics, projection_jacobian
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from ply_audit import audit, columns, read_vertices

NAMES=('sapiens_native','dp2_native','sapiens_native_matched','dp2_native_matched')


def require(ok,msg):
    if not ok: raise ValueError(msg)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def stats(a):
    a=np.asarray(a)
    require(np.isfinite(a).all(),'nonfinite diagnostic')
    if not a.size:return None
    return dict(count=int(a.size),median=float(np.median(a)),p95=float(np.quantile(a,.95)))


def load_candidate(root,name,meta,hw,stride):
    folder=(root/name).resolve()
    require(folder.is_relative_to(root),'candidate folder outside report')
    ply=folder/'surface.ply'; samples=folder/'samples.npz'
    require(ply.resolve().is_relative_to(folder) and samples.resolve().is_relative_to(folder),'candidate path escaped')
    require((root/meta['ply']).resolve()==ply.resolve(),'unexpected PLY path')
    require(digest(ply)==meta['ply_sha256'] and digest(samples)==meta['samples_sha256'],'candidate seal mismatch')
    require([meta[k] for k in ('color_encoding','quaternion','scale_encoding','opacity_encoding')]==['sRGB_SH0','WXYZ','log','logit'],'encoding mismatch')
    ar=audit(ply,mmap=False)
    require(ar['status']=='passed' and not ar['nonpositive_z'] and not ar['nonunit_quaternion'],'PLY audit failed')
    v,_=read_vertices(ply,mmap=False)
    require(not any(k.startswith('f_rest_') for k in v.dtype.names) and len(v)==meta['gaussians'],'expected sealed SH0 rows')
    with np.load(samples,allow_pickle=False) as s: uv=s['uv']; normal=s['normal']
    h,w=hw
    require(uv.shape==(len(v),2) and uv.dtype.kind in 'iu' and np.all(uv>=0) and np.all(uv[:,0]<w) and np.all(uv[:,1]<h) and not (uv%stride).any(),'invalid source UV')
    keys=uv[:,1].astype(np.int64)*w+uv[:,0]
    require(np.all(np.diff(keys)>0),'expected unique raster-ordered samples')
    require(normal.shape==(len(v),3) and np.isfinite(normal).all() and np.allclose(np.linalg.norm(normal,axis=1),1,atol=1e-4,rtol=0),'invalid normals')
    q=columns(v,['rot_0','rot_1','rot_2','rot_3'])
    R=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()
    require(np.allclose(np.abs((R[:,:,2]*normal).sum(1)),1,atol=1e-4,rtol=0),'normal/rotation mismatch')
    color=.5+.28209479177387814*columns(v,['f_dc_0','f_dc_1','f_dc_2'])
    require(np.isfinite(color).all() and (color>=-1e-6).all() and (color<=1+1e-6).all(),'invalid DC color')
    return dict(means=columns(v,['x','y','z']),quats=q,scales=np.exp(columns(v,['scale_0','scale_1','scale_2'])),opacities=expit(v['opacity']),srgb=color.clip(0,1),normal=normal,uv=uv),{ply:meta['ply_sha256'],samples:meta['samples_sha256']}


def subset_check(native,matched,hw):
    w=hw[1]
    key=lambda d:d['uv'][:,1].astype(np.int64)*w+d['uv'][:,0]
    k=key(native); m=key(matched); ix=np.searchsorted(k,m)
    require(len(m)>0 and (ix<len(k)).all() and np.array_equal(k[ix],m),'matched pixels missing from native')
    require(all(np.array_equal(native[n][ix],v) for n,v in matched.items()),'matched data differs from native')


def measures(d,K,hw,stride):
    p=d['means']; uv=d['uv']; n=d['normal']; s=d['scales']; h,w=hw
    idx=np.full((h,w),-1,np.int32); x,y=uv.T;idx[y,x]=np.arange(len(p),dtype=np.int32)
    result=dict(rows=len(p),thickness_to_minor=stats(s[:,2]/s[:,1]),tangent_anisotropy=stats(s[:,0]/s[:,1]),axes={})
    # Explicit same-raster neighbor distances, not an estimate of independent
    # native network samples. Restrict centered residual to continuous triples.
    for name,dx,dy in [('x',stride,0),('y',0,stride)]:
        near=(x+dx<w)&(y+dy<h); i=np.flatnonzero(near); j=idx[y[i]+dy,x[i]+dx]; good=j>=0;i,j=i[good],j[good]
        dist=np.linalg.norm(p[j]-p[i],axis=1)
        z=np.minimum(p[i,2],p[j,2]); continuous=(dist>1e-10)&(dist<.035*z)
        dot=np.abs(np.sum(n[i]*n[j],axis=1)).clip(0,1)
        a=dict(edges=len(i),continuous_edges=int(continuous.sum()),edge_length_over_z=stats(dist/z),continuous_normal_angle_deg=stats(np.degrees(np.arccos(dot[continuous]))))
        i,j=i[continuous],j[continuous]
        inside=(x[i]>=dx)&(y[i]>=dy);i,j=i[inside],j[inside];k=idx[y[i]-dy,x[i]-dx];good=k>=0;i,j,k=i[good],j[good],k[good]
        l=np.linalg.norm(p[k]-p[i],axis=1); good=(l>1e-10)&(l<.035*np.minimum(p[k,2],p[i,2]))
        i,j,k,l=i[good],j[good],k[good],l[good]
        # Dimensionless normal displacement of the midpoint from the local chord.
        span=l+np.linalg.norm(p[j]-p[i],axis=1)
        a['normal_chord_residual_over_spacing']=stats(np.abs(np.sum((p[j]+p[k]-2*p[i])*n[i],axis=1))/span)
        result['axes'][name]=a
    if K is not None:
        K=intrinsics(K)
        uvp=p@K.T; err=np.linalg.norm(uvp[:,:2]/uvp[:,2:]-uv,axis=1)
        # Projection of the full 3D covariance, before raster antialias filters.
        e=[]
        for i in range(0,len(p),65536):
            sl=slice(i,i+65536);q=d['quats'][sl]
            R=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()
            A=projection_jacobian(p[sl],K)@(R*s[sl,None,:])
            e.append(np.sqrt(np.maximum(np.linalg.eigvalsh(A@A.transpose(0,2,1)),0)))
        e=np.concatenate(e)
        result.update(native_camera_reprojection_px=stats(err),projected_minor_sigma_px=stats(e[:,0]),projected_major_sigma_px=stats(e[:,1]),camera_note='provider hypothesis, not independent camera or metric truth')
    return result


def display_registration(alignment,case,point_sha,dp_sha,point_batch_sha,dp_batch_sha,K):
    require(alignment['schema']=='sharp2.9e.pointmap_align_diagnostic/1' and alignment['pointmap_report_sha256']==point_batch_sha and alignment['dp2_report_sha256']==dp_batch_sha,'alignment report provenance mismatch')
    row=alignment['cases'][case]
    require(row['status']=='diagnostic_complete' and row['pointmap_sha256']==point_sha and row['dp2_sha256']==dp_sha and np.allclose(row['K_unchanged'],K,atol=1e-8,rtol=0),'alignment evidence mismatch')
    t=row['translated'];scale=float(t['dp2_relative_scale_fit_train']); offset=np.asarray(t['translation_xyz_model_units'],float)*scale
    require(np.isfinite(scale) and scale>0 and offset.shape==(3,) and np.isfinite(offset).all(),'invalid display registration')
    return dict(scale=scale,offset=offset.tolist(),holdout_projection_compatible=bool(t['holdout_projection_compatible']),heldout_reprojection_px=t.get('heldout_reprojection_px'),policy='translation plus uniform scale fitted previously; camera-only display; not anatomical registration')


def run(native_report,output,*,alignment_report=None,render=False,max_pixels=1_500_000,refine_normals=False):
    require(type(max_pixels)==int and 1<=max_pixels<=4_000_000,'invalid raster budget')
    path=Path(native_report).resolve(strict=True); root=path.parent; seals={path:digest(path)}; r=read(path)
    require(r['schema']=='sharp2.native_surface_candidates/1' and r['status']=='diagnostic_complete','expected completed native export')
    require(set(r['variants'])==set(NAMES),'requires paired native and matched exports')
    hw=tuple(r['grid_hw']);stride=r['stride'];require(len(hw)==2 and all(type(v)==int and v>0 for v in hw) and np.prod(hw)<=16_000_000 and type(stride)==int and stride>=1,'invalid grid')
    # Verify all external inputs, including raw evidence and source image.
    batches={}
    for name,sha in r['input_sha256'].items():
        p=Path(name).resolve(strict=True);require(digest(p)==sha,'native evidence changed');seals[p]=sha
        if p.name=='batch-report.json':
            b=read(p)
            if b['schema']=='sharp2.9e.pointmap_batch/1': kind='point'
            elif b['schema']=='sharp2.9e.evidence_batch/1' and b['stage']=='dp2': kind='dp'
            else:continue
            require(kind not in batches,'ambiguous input batch');batches[kind]=(p,b)
    require(set(batches)=={'point','dp'},'missing source batches')
    pr,pb=batches['point'];dr,db=batches['dp']
    pa=Path(pb['cases'][r['case']]['artifact']).resolve(strict=True);da=Path(db['cases'][r['case']]['artifact']).resolve(strict=True)
    require(pa in seals and da in seals and seals[pa]==pb['cases'][r['case']]['artifact_sha256'] and seals[da]==db['cases'][r['case']]['artifact_sha256'],'source batch artifact mismatch')
    out=Path(output).resolve(); protected=[ROOT,root,*[p.parent for p in seals]]
    if alignment_report:
        ap=Path(alignment_report).resolve(strict=True);seals[ap]=digest(ap);protected.append(ap.parent)
    require(not out.exists() and not any(out.is_relative_to(p) for p in protected),'fresh output outside inputs required')
    require(not render or alignment_report,'common orthographic display requires explicit alignment report')
    data={}
    for name in NAMES:
        data[name],hs=load_candidate(root,name,r['variants'][name],hw,stride);seals.update(hs)
    s,d,sm,dm=(data[k] for k in NAMES)
    subset_check(s,sm,hw);subset_check(d,dm,hw)
    require(np.array_equal(sm['uv'],dm['uv']) and len(sm['uv'])==r['common_uv_rows'] and np.array_equal(sm['srgb'],dm['srgb']),'matched UV/RGB mismatch')
    K=intrinsics(r['variants']['dp2_native']['reference_K']); Ks=r['variants']['sapiens_native']['footprint_K']
    reg=display_registration(read(ap),r['case'],seals[pa],seals[da],seals[pr],seals[dr],K) if alignment_report else None
    result=dict(schema='sharp2.native_surface_audit/1',status='incomplete',case=r['case'],grid_hw=list(hw),stride=stride,common_rows=len(sm['uv']),source_resolution=r['variants']['sapiens_native']['source'].get('raw_inference_hw'),resolution_note='export grid and Gaussian count are not independent geometric resolution',registration=reg,variants={},metric_validated=False,F_ready=False,geometry_published=False,independent_view_validated=False)
    out.mkdir(parents=True,exist_ok=False)
    try:
        for name in NAMES:
            result['variants'][name]=measures(data[name],Ks if name.startswith('sapiens') else K,hw,stride)
        if refine_normals:
            from native_normal_refinement import refine
            from canonical_ply import write as write_ply
            for name in NAMES[:2]:
                refined,radii,rr=refine(data[name],hw,stride)
                key=name+'_robust';data[key]=refined
                folder=out/key;folder.mkdir()
                vertices,_=read_vertices(root/name/'surface.ply',mmap=False);vertices=vertices.copy()
                for j in range(4):vertices['rot_'+str(j)]=refined['quats'][:,j]
                ply=folder/'surface.ply';write_ply(ply,vertices)
                check,_=read_vertices(ply,mmap=False)
                require(np.array_equal(check,vertices),'normal-only PLY roundtrip mismatch')
                np.savez_compressed(folder/'samples.npz',uv=refined['uv'],normal=refined['normal'],radius=radii)
                result['variants'][key]=measures(refined,Ks if name.startswith('sapiens') else K,hw,stride)
                result['variants'][key]['refinement']=dict(rr,ply_sha256=digest(ply),samples_sha256=digest(folder/'samples.npz'))
        if render:
            spec=importlib.util.spec_from_file_location('ortho9e',Path(__file__).with_name('Sharp2-9E-visual-ortho.py'));ortho=importlib.util.module_from_spec(spec);spec.loader.exec_module(ortho)
            angles=(0,-30,30,-60,60,-90,90)
            frame=ortho.ortho_frame(d['means'],np.ones(len(d['means']),bool),hw,max_pixels,angles)
            frame['reference']='DP2 exported native GS centers, robust bounds for framing only'
            result['frame']=frame
            for name in data:
                dest=out/name;dest.mkdir(exist_ok=True)
                result['variants'][name]['render']=ortho.render_ortho(data[name],frame,dest,display_scale=reg['scale'] if name.startswith('sapiens') else 1.,display_offset=reg['offset'] if name.startswith('sapiens') else (0.,0.,0.))
            for mode in ('rgb','gray','alpha'):
                for angle in angles:
                    for label,names in [('native',NAMES[:2]),('matched',NAMES[2:])]:
                        ortho.sheet(out/f'{label}_{angle:+03d}_{mode}.png',None,[(n,out/n) for n in names],angle,mode)
                    if refine_normals:
                        for n in NAMES[:2]:
                            ortho.sheet(out/f'{n}_refinement_{angle:+03d}_{mode}.png',None,[(v,out/v) for v in (n,n+'_robust')],angle,mode)
        require(all(digest(p)==sha for p,sha in seals.items()),'input changed during audit')
        result['status']='diagnostic_complete'
    except BaseException:
        result['status']='blocked';raise
    finally:
        result['input_sha256']={str(p):sha for p,sha in seals.items()};atomic_manifest(out/'report.json',result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--native-report',required=True);p.add_argument('--output',required=True);p.add_argument('--alignment-report');p.add_argument('--render',action='store_true');p.add_argument('--refine-normals',action='store_true');p.add_argument('--max-pixels',type=int,default=1_500_000)
    a=p.parse_args();r=run(**vars(a));print(r['status'],Path(a.output)/'report.json')

"""Compare a source-bound MHR hypothesis with aligned visible depth, read-only."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from camera_contract import intrinsics
from mhr_evidence import raster_envelope,compare_visible
from sam3d_body_export import REVISION


def run(job,raw,mask,output,*,sapiens=None,max_pixels=250000):
    from native_reference import verify
    from perspective_audit import raster_grid
    job,raw,mask,out=map(lambda p:Path(p).resolve(),(job,raw,mask,output))
    if out==job or out.is_relative_to(job):raise ValueError('output must be outside producer job')
    if not 1<=max_pixels<=1_100_000:raise ValueError('invalid raster budget')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta['kind']!='image' or len(meta['frames'])!=1 or float(meta.get('metric_scale',1))!=1:raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name'];r=verify(job,frame)
    h,w=r['image_hw'];f=r['focal_px'];image=job/'cache'/f'{frame}.png';depth=job/'cache'/f'{frame}.npz'
    paths={'image':image,'depth':depth,'mask':mask,'mhr':raw,'animation':job/'animation.json','native_manifest':job/'native_reference'/f'{frame}.json','native_ply':job/'native_reference'/f'{frame}.ply'}
    if sapiens is not None:paths['sapiens']=Path(sapiens).resolve()
    hashes={k:digest(v) for k,v in paths.items()}
    if hashes['image']!=r['source_sha256']['image'] or hashes['depth']!=r['source_sha256']['depth_cache'] or hashes['native_ply']!=r['ply_sha256']:raise ValueError('native source mismatch')
    K=intrinsics(f,(h,w));native_K=K.copy();native_K[:2,2]+=.5
    with np.load(raw,allow_pickle=False) as d:
        if str(d['schema'].item())!='sharp2.mhr_evidence/1' or str(d['source_revision'].item())!=REVISION or str(d['image_sha256'].item())!=hashes['image'] or str(d['mask_sha256'].item())!=hashes['mask'] or tuple(d['image_hw'])!=(h,w) or not np.allclose(d['K_native'],native_K,atol=1e-4,rtol=1e-6):raise ValueError('MHR source or camera mismatch')
        v,faces=d['vertices'],d['faces'];projection=float(d['image_projection_max_px'])
        if not np.isfinite(projection) or not 0<=projection<=.5:raise ValueError('MHR projection not qualified')
    shape,k=raster_grid(f,(h,w),max_pixels);k[:2,2]-=.5;hh,ww=shape
    front,back=raster_envelope(v,faces,k,shape)
    with Image.open(mask) as im:
        if im.mode not in ('1','L') or im.size!=(w,h):raise ValueError('mask grid mismatch')
        m=np.asarray(im.convert('L').resize((ww,hh),Image.Resampling.NEAREST))>=128
    def resize(z):
        if z.shape!=(h,w):raise ValueError('depth grid mismatch')
        # Nearest preserves discontinuities; diagnostic only at resized pixel centres.
        return np.asarray(Image.fromarray(z.astype(np.float32)).resize((ww,hh),Image.Resampling.NEAREST))
    with np.load(depth,allow_pickle=False) as d:dp=resize(d['depth'])
    report=dict(schema='sharp2.mhr_audit/1',input_sha256=hashes,projection_max_px=projection,raster_hw=list(shape),intrinsics=k.tolist(),geometry_published=False,metric_validated=False,independent_view_validated=False,role='inferred mesh nearest/farthest intersections; not occupancy, no automatic fitting',dp2=compare_visible(front,dp,m))
    arrays=dict(front=front,back=back,subject=m,dp2=dp)
    if sapiens is not None:
        with np.load(paths['sapiens'],allow_pickle=False) as d:
            if str(d['image_sha256'].item())!=hashes['image'] or str(d['convention'].item())!='camera_z_m_aligned' or 'reference_intrinsics' not in d or not np.allclose(d['reference_intrinsics'],K,rtol=1e-6,atol=1e-4):raise ValueError('Sapiens aligned camera contract required')
            z=resize(d['depth']);alpha=resize(d['alpha'])
        arrays['sapiens']=z;report['sapiens']=compare_visible(front,z,m&(alpha>.8))
    if hashes!={k:digest(v) for k,v in paths.items()}:raise ValueError('inputs changed')
    out.mkdir(parents=True,exist_ok=False);np.savez_compressed(out/'maps.npz',**arrays);report['maps_sha256']=digest(out/'maps.npz');atomic_manifest(out/'report.json',report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job');p.add_argument('raw');p.add_argument('mask');p.add_argument('--output',required=True);p.add_argument('--sapiens');p.add_argument('--max-pixels',type=int,default=250000);a=p.parse_args();print(json.dumps(run(a.job,a.raw,a.mask,a.output,sapiens=a.sapiens,max_pixels=a.max_pixels),indent=2,allow_nan=False))

"""Read-only HD input from the sealed, rectified native RGB of a still job.
No inference or fake detail from enlarging the processed cache. Integer pixel K.
"""
import argparse
import json
from pathlib import Path
import math
import numpy as np
from PIL import Image
from camera_contract import intrinsics, resize_crop
from metric_integrity import digest
from metric_artifacts import atomic_manifest


def _resize(im, hw):
    return im.resize((hw[1], hw[0]), Image.Resampling.LANCZOS) if im.size != (hw[1], hw[0]) else im.copy()


def prepare(job, output, max_mp=4.):
    from native_reference import verify
    from pipeline import Cache
    from engine import analysis_dimensions
    job, out = Path(job).resolve(strict=True), Path(output).resolve()
    if out == job or out.is_relative_to(job) or out.exists():
        raise ValueError('new output directory outside producer job required')
    if not math.isfinite(max_mp) or max_mp < 0: raise ValueError('invalid max_mp')
    animation = job/'animation.json'
    meta = json.loads(animation.read_text(encoding='utf-8'))
    if meta['kind'] != 'image' or len(meta['frames']) != 1 or float(meta.get('metric_scale',1)) != 1:
        raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name']; nr=verify(job,frame)
    cache=job/'cache'; seal=cache/'complete.json'; manifest=cache/'depth_manifest.json'
    if not Cache(job).valid('cache'): raise ValueError('unsealed or corrupt source cache')
    sealed=json.loads(seal.read_text()); m=json.loads(manifest.read_text())
    entries=[x for x in m['frames'] if x['name']==frame]
    if len(entries)!=1: raise ValueError('missing or ambiguous camera frame')
    c=entries[0]['camera_context']; ph,pw=nr['image_hw']; nh,nw=c['native_hw']
    if c['processed_hw']!=[ph,pw] or c['axes']!='x_right_y_down_z_forward' or c['pixel_centers']!='integer':
        raise ValueError('unsupported source camera contract')
    if min(nh,nw)<1 or nh<ph or nw<pw: raise ValueError('invalid native grid')
    image=cache/f'{frame}.png'; native=cache/f'{frame}.native.png' if (nh,nw)!=(ph,pw) else image
    for p in (image,native,manifest,cache/f'{frame}.npz'):
        if sealed.get(p.name)!=digest(p): raise ValueError('HD source not sealed: '+p.name)
    paths=[animation,seal,manifest,image,native,cache/f'{frame}.npz',job/'native_reference'/f'{frame}.json',job/'native_reference'/f'{frame}.ply']
    hashes={str(p):digest(p) for p in paths}
    K=intrinsics(nr['focal_px'],(ph,pw)); native_K=intrinsics(c['native_intrinsics_assumed'])
    if not np.allclose(K,c['effective_model_intrinsics'],rtol=1e-8,atol=1e-6): raise ValueError('sealed camera mismatch')
    A=np.array([[pw/nw,0,(pw/nw-1)/2],[0,ph/nh,(ph/nh-1)/2],[0,0,1.]])
    if not np.allclose(A,c['grid_transform'],rtol=1e-8,atol=1e-8) or not np.allclose(A@native_K,c['grid_transformed_intrinsics'],rtol=1e-8,atol=1e-6): raise ValueError('source camera transform mismatch')
    # DP2 only supports a centered scalar focal. Reject nontrivial anisotropy.
    if not np.allclose(native_K,intrinsics(native_K[0,0],(nh,nw)),rtol=1e-8,atol=1e-6) or abs((A@native_K)[1,1]/K[1,1]-1)>.002:
        raise ValueError('unsupported native camera or anisotropy')
    hw=analysis_dimensions(nh,nw,max_mp)
    if hw[0]<ph or hw[1]<pw: raise ValueError('HD grid must not be smaller than processed grid')
    with Image.open(native) as f: im=f.convert('RGB')
    with Image.open(image) as f: ref=f.convert('RGB')
    if im.size!=(nw,nh) or ref.size!=(pw,ph) or not np.array_equal(np.asarray(_resize(im,(ph,pw))),np.asarray(ref)):
        raise ValueError('native RGB does not reproduce processed cache')
    hh,ww=hw; transformed=resize_crop(native_K,ww/nw,hh/nh); effective=intrinsics(transformed[0,0],hw)
    discrepancy=float(transformed[1,1]/effective[1,1]-1)
    if abs(discrepancy)>.002: raise ValueError('HD scalar focal assumption exceeds anisotropy tolerance')
    out.mkdir(parents=True,exist_ok=False)
    _resize(im,hw).save(out/'rgb.png')
    if any(digest(p)!=sha for p,sha in hashes.items()): raise ValueError('producer changed during HD preparation')
    report=dict(schema='sharp2.hd_context/1',status='diagnostic_only',job=str(job),frame=frame,source_sha256=hashes,
                rgb_sha256=digest(out/'rgb.png'),native_hw=[nh,nw],processed_hw=[ph,pw],target_hw=list(hw),
                native_K=native_K.tolist(),reference_K=effective.tolist(),grid_transformed_K=transformed.tolist(),
                relative_fy_difference=discrepancy,processed_to_hd=resize_crop(np.eye(3),ww/pw,hh/ph).tolist(),
                input_resolution_increased=hh*ww>ph*pw,metric_validated=False,geometry_published=False)
    atomic_manifest(out/'context.json',report)
    return report


def load(folder):
    folder=Path(folder).resolve(strict=True); r=json.loads((folder/'context.json').read_text(encoding='utf-8'))
    if r['schema']!='sharp2.hd_context/1' or r['status']!='diagnostic_only': raise ValueError('invalid HD context')
    if digest(folder/'rgb.png')!=r['rgb_sha256']: raise ValueError('HD RGB digest mismatch')
    with Image.open(folder/'rgb.png') as im: hw=[im.height,im.width]
    if hw!=r['target_hw']: raise ValueError('HD raster mismatch')
    K=intrinsics(r['reference_K']); native=intrinsics(r['native_K']); nh,nw=r['native_hw']; h,w=hw
    if h>nh or w>nw or not np.allclose(K,intrinsics(native[0,0]*w/nw,hw),rtol=1e-8,atol=1e-6): raise ValueError('HD camera mismatch')
    return r, folder/'rgb.png', K

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job');p.add_argument('--output',required=True);p.add_argument('--max-mp',type=float,default=4.);a=p.parse_args();print(json.dumps(prepare(a.job,a.output,a.max_mp),indent=2,allow_nan=False))

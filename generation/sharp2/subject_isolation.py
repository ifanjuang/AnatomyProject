"""Conservative source-view mask isolation of a sealed native SHARP still.

An aligned grayscale mask is user-supplied; white=subject, black=background,
intermediate values=unknown. Only high background contribution rows may be
removed. Occluded/ambiguous rows remain. No geometry smoothing or inpainting.
A separate PLY is optional and is never a certified 3D segmentation.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from native_visibility import masses, _render, probe
from metric_integrity import digest
from metric_artifacts import atomic_manifest

MIN_MASS = .05
MIN_SHARE = .995
ALPHA_MAX = .005
RGB_MAX = .005
MAX_PIXELS = 1_100_000


def mask_regions(mask, margin=2):
    if mask.ndim != 2 or mask.dtype != torch.uint8 or type(margin) is not int or not 0 <= margin <= 16:
        raise ValueError('expected aligned uint8 mask and margin 0..16')
    # No automatic resampling, no inference at uncertain matte boundaries.
    fg, bg = mask >= 250, mask <= 5
    def erode(m):
        if not margin:
            return m
        import torch.nn.functional as F
        x = F.pad((~m).float()[None,None], (margin,)*4, value=1.)
        return F.max_pool2d(x, 2*margin+1, stride=1)[0,0] == 0
    return erode(fg), erode(bg)


def classify(g, mask, focal, backend, margin=2):
    fg,bg=mask_regions(mask,margin)
    if not bool(fg.any() and bg.any()):
        raise ValueError('mask needs nonempty eroded subject and background regions')
    a=masses(g,fg,focal,tuple(mask.shape),backend)
    b=masses(g,bg,focal,tuple(mask.shape),backend)
    if not torch.allclose(a['total_mass'],b['total_mass'],rtol=2e-3,atol=1e-4):
        raise ValueError('inconsistent contribution totals')
    total=a['total_mass']; visible=total>=MIN_MASS
    if bool((a['admitted_mass']+b['admitted_mass']>total+1e-4).any()):
        raise ValueError('overlapping mask mass')
    # 0 = unknown, 1 = subject evidence, 2 = background evidence.
    # Require positive mass in the relevant region; never label a hidden row
    # background merely from its projected centre or native layer index.
    label=torch.zeros_like(total,dtype=torch.uint8)
    label[visible&(a['admitted_share']>=MIN_SHARE)]=1
    label[visible&(b['admitted_share']>=MIN_SHARE)]=2
    return dict(label=label,total_mass=total,subject_share=a['admitted_share'],background_share=b['admitted_share'])


def subset(g, keep):
    return type(g)(*(x[:,keep] for x in g))


@torch.no_grad()
def source_gate(g, candidate, mask, focal, backend, margin=2):
    _,bg=mask_regions(mask,margin)
    # Protect ALL non-background pixels, including uncertain boundaries.
    keep=~bg
    a,aa=_render(g,g.colors[0],focal,tuple(mask.shape),backend)
    b,ba=_render(candidate,candidate.colors[0],focal,tuple(mask.shape),backend)
    if not all(bool(torch.isfinite(x).all()) for x in (a,aa,b,ba)):
        raise ValueError('nonfinite source render')
    d=(a[0]-b[0]).abs().amax(-1); ad=(aa[0,...,0]-ba[0,...,0]).abs()
    r=dict(rgb_max=float(d[keep].max()),alpha_max=float(ad[keep].max()),
           protected_pixels=int(keep.sum()),rgb_limit=RGB_MAX,alpha_limit=ALPHA_MAX)
    r['accepted']=r['rgb_max']<=RGB_MAX and r['alpha_max']<=ALPHA_MAX
    return r


def run(job, mask_path, output, *, margin=2, export=False, device='cuda', backend=None):
    from native_reference import verify
    from enhanced_ply import inspect, to_linear, write
    from ply_audit import columns
    from multisource_job import G
    from native_transport import state
    from raster_backend import RasterBackend
    job=Path(job).resolve(strict=True); out=Path(output).resolve(); mp=Path(mask_path).resolve(strict=True)
    if out==job or out.is_relative_to(job):raise ValueError('output must be outside producer job')
    if backend is None and (device!='cuda' or not torch.cuda.is_available()):raise RuntimeError('native isolation requires CUDA')
    animation=job/'animation.json'; ah=digest(animation)
    anim=json.loads(animation.read_text(encoding='utf-8'))
    if anim.get('kind')!='image' or len(anim['frames'])!=1 or float(anim.get('metric_scale',1))!=1:
        raise ValueError('expected unscaled still')
    frame=anim['frames'][0]['name']; nr=verify(job,frame)
    h,w=nr['image_hw'];f=nr['focal_px']
    if h*w>MAX_PIXELS:raise ValueError('pilot limited to 1.1 MP')
    inputs=dict(native=job/'native_reference'/f'{frame}.ply',manifest=job/'native_reference'/f'{frame}.json',
        image=job/'cache'/f'{frame}.png',depth_cache=job/'cache'/f'{frame}.npz',mask=mp,animation=animation)
    hashes={k:digest(v) for k,v in inputs.items()}
    if hashes['native']!=nr['ply_sha256'] or hashes['image']!=nr['source_sha256']['image'] or hashes['depth_cache']!=nr['source_sha256']['depth_cache'] or hashes['animation']!=ah:
        raise ValueError('source changed after verification')
    from subject_mask import read_aligned_mask
    mask=read_aligned_mask(mp,inputs['image'],(h,w))
    with Image.open(inputs['image']) as im:
        if im.size!=(w,h):raise ValueError('cached image grid mismatch')
    raster=backend if backend is not None else RasterBackend()
    v,_=inspect(inputs['native'],f,w,h,mmap=False)
    def ten(x):return torch.as_tensor(np.array(x,copy=True),device=device,dtype=torch.float32)
    c=.5+.28209479177387814*columns(v,('f_dc_0','f_dc_1','f_dc_2'))
    if np.any((c<-1e-6)|(c>1+1e-6)):raise ValueError('invalid native color')
    g=G(ten(columns(v,('x','y','z')))[None],ten(columns(v,('scale_0','scale_1','scale_2'))).exp()[None],
        ten(columns(v,('rot_0','rot_1','rot_2','rot_3')))[None],ten(to_linear(np.clip(c,0,1)))[None],ten(v['opacity']).sigmoid()[None])
    m=torch.as_tensor(mask,device=device)
    out.mkdir(parents=True,exist_ok=False)
    dest=out/'PLY'/f'{frame}.ply'
    r=dict(schema='sharp2.subject_isolation/1',status='failed',job=str(job),frame=frame,input_sha256=hashes,
        independent_view_validated=False,geometry_validated=False,geometry_published=False,margin=margin,
        role='source-view mask evidence only; hidden and ambiguous rows retained',
        labels={'0':'unknown','1':'subject_evidence','2':'background_evidence'},min_mass=MIN_MASS,min_share=MIN_SHARE)
    try:
        r['visibility_probe']=probe(raster,device)
        rows=classify(g,m,f,raster,margin)
        labels=rows['label'];keep=labels!=2
        r['counts']={name:int((labels==i).sum()) for i,name in ((0,'unknown'),(1,'subject'),(2,'background'))}
        p=out/'row_labels.npz'
        np.savez_compressed(p,**{k:t.detach().cpu().numpy() for k,t in rows.items()},kept_native_ids=torch.where(keep)[0].cpu().numpy())
        r['row_artifact']=dict(path=p.name,sha256=digest(p),layout='native LHW')
        r['status']='diagnostic_only'
        if bool((labels==1).any() and (~keep).any()):
            candidate=subset(g,keep)
            r['source_gate']=source_gate(g,candidate,m,f,raster,margin)
            r['status']='source_gate_passed' if r['source_gate']['accepted'] else 'rollback'
            if export and r['source_gate']['accepted'] and backend is None:
                final=state(candidate);final['ids']=torch.where(keep)[0].cpu().numpy();original=state(g)
                dest.parent.mkdir();write(dest,final,f,w,h,source_vertices=v,original_state=original)
                r.update(status='published_source_view_candidate',geometry_published=True,ply=dict(path=dest.relative_to(out).as_posix(),sha256=digest(dest)))
        else:r['reason']='no_confident_subject_or_background_rows'
        if any(digest(v)!=hashes[k] for k,v in inputs.items()):raise ValueError('input changed during isolation')
        atomic_manifest(out/'report.json',r)
    except BaseException as e:
        dest.unlink(missing_ok=True);r.update(status='failed',geometry_published=False,error=str(e));r.pop('ply',None)
        atomic_manifest(out/'report.json',r);raise
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('mask',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--margin',type=int,default=2);p.add_argument('--export',action='store_true');a=p.parse_args()
    print(json.dumps(run(a.job,a.mask,a.output,margin=a.margin,export=a.export),indent=2,allow_nan=False))

if __name__=='__main__':main()

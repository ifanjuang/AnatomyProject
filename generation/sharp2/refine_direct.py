"""Isolated photometric pilot for Sharp2 Direct GS only.

Optimize degree-zero colors, keeping positions, scales, rotations, opacity and
camera fixed. Original job is never rewritten. No claim of novel-view recovery.
"""
import argparse
import json
import math
import re
import shutil
import time
import uuid
from pathlib import Path
import numpy as np
from PIL import Image
from ply_audit import audit, columns, read_vertices

SH0=0.28209479177387814
RGB_FIELDS=('f_dc_0','f_dc_1','f_dc_2')


def rgb_from_sh(sh): return np.clip(.5+SH0*np.asarray(sh),0,1)
def sh_from_rgb(rgb): return (np.asarray(rgb)-.5)/SH0


def load_reference(job, frame):
    job=Path(job).resolve(); meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta.get('sampling') not in ('adaptive','uniform','surface'): raise ValueError('This pilot accepts Direct GS jobs only; SHARP color/metadata conventions not verified')
    if not re.fullmatch(r'\d{6,}',frame): raise ValueError('Invalid frame name')
    records=[m for m in meta['frames'] if m['name']==frame]
    if len(records)!=1: raise ValueError('Frame not uniquely present in manifest')
    m=records[0]; f=float(m['focal_px']);
    if not math.isfinite(f) or f<=0: raise ValueError('Invalid focal length')
    # Use original cache RGB, not an export potentially blackened by clipping.
    with Image.open(job/'cache'/(frame+'.png')) as im: rgb=np.asarray(im.convert('RGB'))
    if rgb.shape[:2]!=(m['height'],m['width']): raise ValueError('Camera / RGB size mismatch')
    ply=job/'PLY'/(frame+'.ply'); result=audit(ply)
    if result['status']!='passed': raise ValueError('PLY failed numeric audit')
    v,header=read_vertices(ply)
    if not isinstance(v,np.memmap) or header['format']!='binary_little_endian' or header['elements']!=['vertex'] or any(n.startswith('f_rest_') for n in v.dtype.names): raise ValueError('Expected native Direct GS binary degree-zero PLY')
    return ply,v,rgb,f


def camera_for_resize(f,w,h,nw,nh):
    # Pixel centers in gsplat are i+0.5. Sharp2 uses pixel index i and (w-1)/2.
    return np.array([[f*nw/w,0,nw/2],[0,f*nh/h,nh/2],[0,0,1]],np.float32)


def write_colors(source, dest, rgb):
    source=Path(source);dest=Path(dest)
    if source.resolve()==dest.resolve() or dest.exists(): raise ValueError('Refinement may not overwrite any PLY')
    v,h=read_vertices(source)
    rgb=np.asarray(rgb,dtype=np.float32)
    if rgb.shape!=(len(v),3) or not np.isfinite(rgb).all() or (rgb<0).any() or (rgb>1).any(): raise ValueError('Invalid colors')
    if not isinstance(v,np.memmap) or h['elements']!=['vertex'] or h['format']!='binary_little_endian' or any(n.startswith('f_rest_') for n in v.dtype.names): raise ValueError('Unsupported PLY for color-only update')
    offset,dtype,count=v.offset,v.dtype,len(v); del v
    tmp=dest.with_suffix('.partial');
    if tmp.exists(): raise FileExistsError(tmp)
    try:
        shutil.copyfile(source,tmp)
        out=np.memmap(tmp,dtype=dtype,mode='r+',offset=offset,shape=(count,)); sh=sh_from_rgb(rgb)
        for i,n in enumerate(RGB_FIELDS):out[n]=sh[:,i]
        out.flush(); del out
        if audit(tmp)['status']!='passed': raise ValueError('Refined PLY failed audit')
        tmp.rename(dest)
    finally: tmp.unlink(missing_ok=True)


def run(job,frame,steps,max_mp,lr,regularization):
    if not 1<=steps<=200 or not math.isfinite(max_mp) or max_mp<0 or not math.isfinite(lr) or not 0<lr<=.1 or not math.isfinite(regularization) or regularization<0: raise ValueError('Invalid refinement settings')
    ply,v,rgb,f=load_reference(job,frame)
    import torch
    from raster_backend import RasterBackend
    rasterization = RasterBackend()
    if not torch.cuda.is_available(): raise RuntimeError('CUDA unavailable')
    torch.cuda.reset_peak_memory_stats()
    h,w=rgb.shape[:2]; ratio=min(1.,math.sqrt(max_mp*1e6/(h*w))) if max_mp else 1.; nw=max(1,int(w*ratio)); nh=max(1,int(h*ratio))
    if (nw,nh)!=(w,h): rgb=np.asarray(Image.fromarray(rgb).resize((nw,nh),Image.Resampling.LANCZOS))
    def tensor(a): return torch.tensor(a,dtype=torch.float32,device='cuda')
    means=tensor(columns(v,('x','y','z'))); quats=tensor(columns(v,('rot_0','rot_1','rot_2','rot_3')))
    scales=tensor(columns(v,('scale_0','scale_1','scale_2'))).exp(); opacities=tensor(np.asarray(v['opacity'])).sigmoid()
    initial=tensor(rgb_from_sh(columns(v,RGB_FIELDS))); color=initial.clone().requires_grad_(True)
    view=torch.eye(4,device='cuda')[None]; K=tensor(camera_for_resize(f,w,h,nw,nh))[None]; target=tensor(rgb)/255.
    def render(c):
        r,a,_=rasterization(means,quats,scales,opacities,c,view,K,nw,nh,packed=True)
        return r[0],a[0,...,0]
    with torch.no_grad():
        before,alpha=render(initial); mask=alpha>=.95
        coverage=float(mask.float().mean().item())
        if not torch.isfinite(before).all() or coverage<.01: raise RuntimeError('Insufficient finite, opaque reference coverage; verify camera and PLY first')
        def mse(r):return ((r[mask]-target[mask])**2).mean()
        base=float(mse(before).item()); best=base; best_colors=initial.clone(); best_step=0
    optimizer=torch.optim.Adam([color],lr=lr)
    history=[base]
    for step in range(1,steps+1):
        optimizer.zero_grad(set_to_none=True); r,_=render(color)
        loss=mse(r)+regularization*(color-initial).square().mean()
        if not torch.isfinite(loss):raise RuntimeError('Nonfinite optimization loss')
        loss.backward()
        if color.grad is None or not torch.isfinite(color.grad).all():raise RuntimeError('Nonfinite color gradient')
        optimizer.step()
        with torch.no_grad():
            color.clamp_(0,1); r,_=render(color); value=float(mse(r).item()); history.append(value)
            if not math.isfinite(value): raise RuntimeError('Nonfinite rendered error')
            if value<best:best=value;best_colors.copy_(color);best_step=step
        print(f'Step {step}/{steps}: masked MSE {value:.8f}',flush=True)
    torch.cuda.synchronize()
    with torch.no_grad(): after,_=render(best_colors)
    def psnr(v):return -10*math.log10(max(v,1e-12))
    accepted=best_step>0 and best<base-max(1e-9,base*1e-5)
    out=Path(job).resolve()/'refinement'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    def image(name,a):Image.fromarray(np.rint(a.detach().cpu().numpy().clip(0,1)*255).astype(np.uint8)).save(out/name)
    image('before.png',before);image('after.png',after);image('target.png',target);image('alpha.png',alpha)
    output=None
    if accepted:
        output=out/(frame+'.ply');write_colors(ply,output,best_colors.detach().cpu().numpy())
    report={'status':'improved' if accepted else 'no_material_improvement','input':str(ply),'output':str(output) if output else None,'mode':'direct_gs_color_only','frame':frame,'vertices':len(v),'render_size':[nw,nh],'source_size':[w,h],'coverage_alpha_ge_0.95':coverage,'masked_mse_before':base,'masked_mse_after':best,'masked_psnr_before':psnr(base),'masked_psnr_after':psnr(best),'best_step':best_step,'history':history,'steps':steps,'lr':lr,'regularization':regularization,'peak_allocated_gib':torch.cuda.max_memory_allocated()/2**30,'geometry_changed':False,'note':'Metrics apply only to the same reference image and covered pixels; no novel-view or metric accuracy claim.'}
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8');print('SHARP2_REFINEMENT='+str(out),flush=True)
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('job',type=Path);p.add_argument('--frame',default='000000');p.add_argument('--steps',type=int,default=12);p.add_argument('--max-mp',type=float,default=1.);p.add_argument('--lr',type=float,default=.015);p.add_argument('--regularization',type=float,default=.02);a=p.parse_args();run(a.job,a.frame,a.steps,a.max_mp,a.lr,a.regularization)

if __name__=='__main__':main()

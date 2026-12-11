"""Separate postprocess; never overwrite original reconstruction."""
import argparse,json,os
from pathlib import Path
import numpy as np
from PIL import Image
from ply_audit import audit,read_vertices
from advanced_gaussians import refine

def run(job,budget,fill=True,subject_mask=None,cache_root=None):
    job=Path(job); meta=json.loads((job/'animation.json').read_text()); m,=meta['frames']; name=m['name']; src=job/'PLY'/(name+'.ply'); v,h=read_vertices(src)
    if h['format']!='binary_little_endian' or h['elements']!=['vertex'] or not isinstance(v,np.memmap):raise ValueError('Unsupported PLY layout')
    if meta['kind']!='image' or meta.get('sampling') is None:raise ValueError('Only verified Direct GS camera/color convention supported')
    folder=job/'semantic'; path=folder/(name+'.refined.npz'); path=path if path.exists() else job/'cache'/(name+'.npz')
    with np.load(path) as a:d=a['depth'].astype(np.float32)*meta['metric_scale']
    d[(d<meta['near'])|((d>meta['far']) if meta['far'] else False)]=np.nan
    rgb=np.asarray(Image.open(job/'cache'/(name+'.png')).convert('RGB')); kw={}
    for mode,keys in [('sam',{'boundary':'boundaries'}),('normals',{'normals':'normals','uncertainty':'uncertainty'})]:
        p=folder/(name+'.'+mode+'.npz')
        if p.exists():
            with np.load(p) as a:kw.update({k:a[val] for k,val in keys.items()})
    subject=None
    if subject_mask:
        im=Image.open(subject_mask).convert('L')
        if im.size!=(d.shape[1],d.shape[0]): raise ValueError('Mask must match analysis RGB grid')
        subject=np.asarray(im)>127
    from shared_geometry import get_maps
    result,report=refine(v,d,rgb,m['focal_px'],budget,fill=fill,subject=subject,near=meta['near'],far=meta['far'],maps=get_maps(d,m['focal_px'],cache_root=cache_root),**kw)
    out=job/'advanced';out.mkdir(exist_ok=True); dest=out/(name+'.ply'); tmp=dest.with_suffix('.partial')
    if dest.exists():raise FileExistsError(dest)
    with src.open('rb') as f:header=f.read(v.offset).decode('ascii')
    header=header.replace('element vertex '+str(len(v))+'\n','element vertex '+str(len(result))+'\n').replace('element vertex '+str(len(v))+'\r\n','element vertex '+str(len(result))+'\r\n')
    try:
        with tmp.open('wb') as f:f.write(header.encode('ascii'));result.tofile(f)
        if audit(tmp)['status']!='passed':raise ValueError('Candidate audit failed')
        tmp.rename(dest)
    finally:tmp.unlink(missing_ok=True)
    report.update(status='candidate',output=str(dest),source=str(src));(out/'report.json').write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('job');p.add_argument('--budget',type=int,default=2500000);p.add_argument('--subject-mask');p.add_argument('--runtime-cache');p.add_argument('--no-fill',action='store_true');a=p.parse_args();print(run(a.job,a.budget,not a.no_fill,a.subject_mask,a.runtime_cache))

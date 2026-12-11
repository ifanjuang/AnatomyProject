"""CPU-only temporary Gaussian PLY from cached camera-Z depth."""
import argparse, math
from pathlib import Path
import numpy as np
from PIL import Image

def points(depth, rgb, focal, near=0, far=0, scale=1, budget=180000):
    if not all(math.isfinite(x) for x in (focal,near,far,scale)) or focal<=0 or scale<=0 or near<0 or far<0 or (far and near>=far): raise ValueError('Invalid camera or clip')
    h,w=depth.shape
    if rgb.shape!=(h,w,3): raise ValueError('RGB/depth mismatch')
    stride=max(1,math.ceil(math.sqrt(h*w/budget)))
    y,x=np.mgrid[0:h:stride,0:w:stride]; z=depth[::stride,::stride]*scale
    ok=np.isfinite(z)&(z>0)&(z>=near)
    if far: ok &= z<=far
    z=z[ok]; x=x[ok]; y=y[ok]
    xyz=np.stack(((x-(w-1)/2)*z/focal,(y-(h-1)/2)*z/focal,z),axis=1)
    radius=np.maximum(z/focal*stride*.55,1e-6)
    return xyz,rgb[::stride,::stride][ok],radius

def write_ply(path,xyz,rgb,radius):
    if not len(xyz): raise ValueError('No points within clipping range')
    names='x y z nx ny nz f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'.split()
    a=np.zeros((len(xyz),len(names)),dtype='<f4'); a[:,:3]=xyz; a[:,6:9]=(rgb.astype(np.float32)/255-.5)/.28209479177387814; a[:,9]=4; a[:,10:13]=np.log(radius[:,None]); a[:,13]=1
    path=Path(path); tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as f:
        f.write(('ply\nformat binary_little_endian 1.0\nelement vertex '+str(len(a))+'\n'+''.join('property float '+n+'\n' for n in names)+'end_header\n').encode()); a.tofile(f)
    tmp.replace(path)

def main():
    p=argparse.ArgumentParser(); p.add_argument('cache'); p.add_argument('output'); p.add_argument('--focal',type=float,default=0); p.add_argument('--near',type=float,default=0); p.add_argument('--far',type=float,default=0); p.add_argument('--scale',type=float,default=1); a=p.parse_args(); cache=Path(a.cache)
    with np.load(cache/'000000.npz') as d:
        xyz,rgb,r=points(d['depth'],np.asarray(Image.open(cache/'000000.png').convert('RGB')),a.focal or float(d['focallength_px']),a.near,a.far,a.scale)
    write_ply(a.output,xyz,rgb,r)
if __name__=='__main__': main()

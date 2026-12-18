"""CPU surface initialization, standard degree-zero 3DGS PLY."""
import math
import numpy as np
from pathlib import Path

def check_max_stretch(value,quality,sampling):
    """Footprint stretch cap: only the surface samplings read it, so reject a silent no-op."""
    if not math.isfinite(value) or value<1: raise ValueError('Invalid surface max stretch: require a finite value >= 1')
    if value!=4 and (quality!='direct' or sampling not in ('surface','surface-native')):
        raise ValueError('Surface max stretch requires Direct GS with surface or surface-native sampling')

def initialize(depth,rgb,focal,budget=2500000,near=0,far=0,sampling="adaptive",max_stretch=4.):
    d=np.asarray(depth,dtype=np.float32); h,w=d.shape
    if rgb.shape!=(h,w,3) or not np.isfinite(focal) or focal<=0 or budget<1: raise ValueError('Invalid input')
    valid=np.isfinite(d)&(d>0)&(d>=near)
    if far: valid &= d<=far
    if sampling in ('adaptive','surface'):
        from adaptive import sample
        x,y,wx,wy=sample(d,rgb,valid,budget)
    elif sampling=='uniform':
        stride=max(1,math.ceil(math.sqrt(h*w/budget)))
        while math.ceil(h/stride)*math.ceil(w/stride)>budget: stride+=1
        y,x=np.mgrid[:h:stride,:w:stride]; keep=valid[y,x]; x=x[keep]; y=y[keep]
        wx=wy=np.full(len(x),stride,np.float32)
    else: raise ValueError('Invalid sampling mode')
    z=d[y,x]
    def project(x,y,z): return np.stack(((x-(w-1)/2)*z/focal,(y-(h-1)/2)*z/focal,z),-1).astype(np.float32)
    xyz=project(x,y,z)
    if sampling=='surface':
        from surface_footprint import footprints
        scales,q=footprints(d,valid,x,y,wx,wy,focal,max_stretch=max_stretch)
        return xyz,rgb[y,x],scales,q
    rx=z/focal*wx*.65; ry=z/focal*wy*.65
    # Local tangents; reject depth discontinuities and use a front-facing fallback.
    xx=np.minimum(x+1,w-1); yy=np.minimum(y+1,h-1)
    dx=d[y,xx]; dy=d[yy,x]; ok=np.isfinite(dx)&np.isfinite(dy)&(abs(dx-z)<.05*z)&(abs(dy-z)<.05*z)&(xx!=x)&(yy!=y)
    dx=np.where(ok,dx,z); dy=np.where(ok,dy,z)
    n=np.cross(project(xx,y,dx)-xyz,project(x,yy,dy)-xyz); norm=np.linalg.norm(n,axis=1); ok &= norm>1e-12
    n=n/np.maximum(norm[:,None],1e-12); n[~ok]=[0,0,1]; n[n[:,2]<0]*=-1
    q=np.stack((1+n[:,2],-n[:,1],n[:,0],np.zeros_like(z)),1); q/=np.linalg.norm(q,axis=1,keepdims=True)
    return xyz,rgb[y,x],np.stack((rx,ry,np.minimum(rx,ry)*.15),1),q

def save(path,xyz,rgb,scales,q):
    if not len(xyz): raise ValueError('No valid surface points')
    names='x y z nx ny nz f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'.split()
    path=Path(path); tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as f:
        f.write(('ply\nformat binary_little_endian 1.0\nelement vertex '+str(len(xyz))+'\n'+''.join('property float '+n+'\n' for n in names)+'end_header\n').encode())
        for i in range(0,len(xyz),65536):
            sl=slice(i,i+65536); a=np.zeros((len(xyz[sl]),17),dtype='<f4'); a[:,:3]=xyz[sl]; a[:,6:9]=(rgb[sl].astype(np.float32)/255-.5)/.28209479177387814; a[:,9]=4; a[:,10:13]=np.log(np.maximum(scales[sl],1e-8)); a[:,13:17]=q[sl]; a.tofile(f)
    tmp.replace(path)

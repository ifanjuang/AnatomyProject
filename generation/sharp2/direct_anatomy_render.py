"""Virtual view diagnostics. CPU reference only for deliberately tiny scenes."""
import numpy as np
import torch
from PIL import Image
from scipy.spatial.transform import Rotation
from perspective_audit import camera
from camera_contract import resize_crop
from enhanced_ply import to_linear,to_srgb

@torch.no_grad()
def render_views(d,K,hw,folder,*,max_pixels=250000,backend=None,pivot_z=None,angles=(0,-15,15,-30,30,-45,45,-60,60)):
    from pathlib import Path
    from raster_backend import RasterBackend
    folder=Path(folder)
    if type(max_pixels)!=int or not 1<=max_pixels<=4_000_000:raise ValueError('invalid render budget')
    cpu=backend is not None
    backend=backend if cpu else RasterBackend();dev='cpu' if cpu else 'cuda'
    h,w=hw;s=min(1.,np.sqrt(max_pixels/(h*w)));hh,ww=max(1,int(h*s)),max(1,int(w*s))
    k=resize_crop(K,ww/w,hh/h);k[:2,2]+=.5
    t=lambda a:torch.as_tensor(a,dtype=torch.float32,device=dev)
    p,q,sc,o,c=map(t,(d['means'],d['quats'],d['scales'],d['opacities'],to_linear(d['srgb'] if 'srgb' in d else d['rgb'].astype(np.float32)/255)))
    pivot=t([0,0,float(np.median(d['means'][:,2])) if pivot_z is None else pivot_z]);rows=[]
    for angle in angles:
        V=camera(pivot,angle,0); pp,qq=p,q; view=V
        if cpu:
            # Existing ReferenceRaster accepts identity extrinsics only.
            pp=p@V[:3,:3].T+V[:3,3];q0=Rotation.from_quat(d['quats'][:,[1,2,3,0]]); qq=t((Rotation.from_matrix(V[:3,:3].numpy())*q0).as_quat()[:,[3,0,1,2]])
            view=torch.eye(4)
        opts=dict(render_mode='RGB',near_plane=1e-6,rasterize_mode='classic')
        if not cpu:opts['packed']=True
        rgb,a,_=backend(pp,qq,sc,o,c,view[None],t(k)[None],ww,hh,**opts)
        # Fixed camera-space diagnostic light on derived surface normals; native
        # SHARP has no validated surface normals and uses constant gray.
        shade=torch.full_like(c,.35)
        if 'normal' in d:
            normal=t(d['normal'])@V[:3,:3].T
            light=t([-.4,-.5,1.]);light=light/light.norm()
            shade=(.12+.60*(normal@light).abs().clamp(0,1))[:,None].expand_as(c).contiguous()
        gray,aa,_=backend(pp,qq,sc,o,shade,view[None],t(k)[None],ww,hh,**opts)
        if not bool(torch.isfinite(rgb).all()&torch.isfinite(gray).all()&torch.isfinite(a).all()) or not torch.allclose(a,aa,atol=2e-4,rtol=2e-3):raise ValueError('invalid render')
        tag=f'yaw_{angle:+03d}'; alpha=a[0,...,0].cpu().numpy().clip(0,1)
        def save(x,name):Image.fromarray(np.rint(to_srgb(x[0].cpu().numpy().clip(0,1))*255).astype(np.uint8)).save(folder/f'{tag}_{name}.png')
        save(rgb,'rgb');save(gray,'gray');Image.fromarray(np.rint(alpha*255).astype(np.uint8)).save(folder/f'{tag}_alpha.png')
        rows.append(dict(yaw=angle,alpha_gt_half_pixels=int((alpha>.5).sum()),alpha_gt_90_pixels=int((alpha>.9).sum()),rgb=f'{tag}_rgb.png',gray=f'{tag}_gray.png',alpha=f'{tag}_alpha.png'))
    return dict(gray_mode='normal_lighting_proxy' if 'normal' in d else 'constant_unlit_gray',backend=backend.version,grid_hw=[hh,ww],K_half_pixel=k.tolist(),pivot_z=float(pivot[2]),views=rows,independent_view_validated=False)

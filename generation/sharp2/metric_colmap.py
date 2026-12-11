"""Write a synchronized, untracked COLMAP text candidate; never promote it."""
from pathlib import Path
import shutil
import numpy as np
from PIL import Image
from colmap_multiview import rotation_to_qvec, _write_point_ply
from metric_pose_graph import rigid


def spatial_seed(xyz, valid, budget):
    if len(valid)<=budget: return valid
    p=xyz[valid].astype(np.float64); lo=p.min(axis=0); extent=p.max(axis=0)-lo
    span=max(float(extent.max()),1e-12)
    # Coarsen until one representative per occupied cell fits the budget.
    resolution=max(1,int(np.ceil(budget**(1/3)))*4)
    while True:
        cell=np.floor((p-lo)/span*resolution).astype(np.int64)
        _,first=np.unique(cell,axis=0,return_index=True)
        if len(first)<=budget or resolution==1: break
        resolution=max(1,resolution//2)
    if len(first)>budget: first=first[np.linspace(0,len(first)-1,budget,dtype=int)]
    return valid[first]


def write_candidate(root, rows, views, base, *, fused=None, max_seed_points=250000):
    if len(rows)!=len(views) or not rows: raise ValueError('incomplete camera set')
    if not all('image' in r for r in rows): return False
    root=Path(root); sparse=root/'sparse'/'0'; sparse.mkdir(parents=True); images=root/'images'; images.mkdir()
    cameras=[]; poses=[]
    for i,(r,(depth,K,T)) in enumerate(zip(rows,views),1):
        h,w=depth.shape; K=np.asarray(K); T=rigid(T)
        if not np.allclose(K[[0,1],[1,0]],0): raise ValueError('COLMAP PINHOLE cannot represent skew')
        src=Path(base)/r['image']
        with Image.open(src) as im:
            if im.size!=(w,h): raise ValueError('image and metric depth dimensions differ')
        name=f'{i:06d}{src.suffix.lower()}'; shutil.copy2(src,images/name)
        W=np.linalg.inv(T); q=rotation_to_qvec(W[:3,:3]); t=W[:3,3]
        cameras.append(f'{i} PINHOLE {w} {h} '+ ' '.join(map(str,[K[0,0],K[1,1],K[0,2],K[1,2]])))
        poses.append(f'{i} '+ ' '.join(map(str,[*q,*t]))+f' {i} {name}\n')
    (sparse/'cameras.txt').write_text('\n'.join(cameras)+'\n',encoding='utf-8')
    (sparse/'images.txt').write_text('\n'.join(poses)+'\n',encoding='utf-8')
    (sparse/'points3D.txt').write_text('# No triangulated tracks; candidate.ply is separate.\n',encoding='utf-8')
    if fused is not None:
        if max_seed_points < 1: raise ValueError('invalid seed budget')
        xyz=np.column_stack([fused[k] for k in ('x','y','z')])
        rgb=np.column_stack([fused[k] for k in ('f_dc_0','f_dc_1','f_dc_2')])
        valid=np.flatnonzero(np.isfinite(xyz).all(axis=1)&np.isfinite(rgb).all(axis=1))
        if not len(valid): raise ValueError('empty metric seed')
        ids=spatial_seed(xyz,valid,max_seed_points)
        _write_point_ply(sparse/'points3D.ply',xyz[ids],np.rint(np.clip(.5+.28209479177387814*rgb[ids],0,1)*255))
    return True

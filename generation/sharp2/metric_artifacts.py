"""Publish the exact processed image grid and metric depth used by the engine."""
from pathlib import Path
import json
import os
import tempfile
import numpy as np
from PIL import Image


def atomic_manifest(path, data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w',encoding='utf-8') as f:
        tmp=Path(f.name)
        try: json.dump(data,f,indent=2,allow_nan=False)
        except BaseException:
            f.close(); tmp.unlink(missing_ok=True); raise
    try: os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)


def record(root,index,name,depth,focal,metadata):
    root=Path(root); folder=root/'metric_artifacts'; folder.mkdir(exist_ok=True)
    image=root/'cache'/f'{name}.png'; ply=root/'PLY'/f'{name}.ply'
    d=np.asarray(depth,dtype=np.float32); h,w=d.shape
    if not np.isfinite(focal) or focal<=0 or not np.any(np.isfinite(d)&(d>0)) or not ply.is_file() or not ply.stat().st_size:
        raise ValueError('incomplete local metric artifact')
    with Image.open(image) as im:
        if im.size!=(w,h): raise ValueError('metric grid mismatch')
    camera=metadata.get('camera_context')
    if camera is not None:
        from camera_contract import intrinsics
        if camera['processed_hw']!=[h,w] or not np.allclose(camera['effective_model_intrinsics'],intrinsics(focal,(h,w)),rtol=1e-9,atol=1e-9):
            raise ValueError('Metric camera context mismatch')
    path=folder/f'{name}.npy'
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        tmp=Path(f.name)
        try: np.save(f,d,allow_pickle=False)
        except BaseException:
            f.close(); tmp.unlink(missing_ok=True); raise
    try: os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)
    from metric_integrity import digest
    row = dict(sha256={k:digest(v) for k,v in (("ply",ply),("depth",path),("image",image))},intrinsics_provenance="centered_focal_assumption",index=index,ply=str(ply.relative_to(root)),depth=str(path.relative_to(root)),image=str(image.relative_to(root)),intrinsics=[[focal,0,(w-1)/2],[0,focal,(h-1)/2],[0,0,1]],source_frame=metadata['frame'],processed_hw=[h,w],native_hw=[metadata.get('native_height'),metadata.get('native_width')],requires_geometry_validation=True)
    if camera is not None:row['camera_context']=camera
    if metadata.get('depth_role'):row['depth_role']=metadata['depth_role']
    splat=metadata.get('splat_grid')
    if splat is not None:
        from camera_contract import intrinsics
        row['splat_grid']={**splat,'intrinsics':intrinsics(splat['focal_px'],(splat['height'],splat['width'])).tolist()}
    return row

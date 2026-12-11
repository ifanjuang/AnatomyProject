"""Build a candidate manifest from explicitly calibrated local artifacts and a graph."""
import json
import os
import tempfile
from PIL import Image
from pathlib import Path
import numpy as np
from metric_pose_graph import rigid


def build(source, graph, destination):
    source=Path(source).resolve(); data=json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or data.get('frame')!='metric_camera_z_m':
        raise ValueError('local metric frame must be declared')
    if not graph.get('accepted'):
        raise ValueError('metric graph not accepted')
    rows=sorted(data['views'],key=lambda r:r['index']); poses=graph['camera_to_world']
    if len(rows)<2 or set(poses)!=set(map(str,range(len(rows)))):
        raise ValueError('incomplete graph')
    result=[]
    for i,r in enumerate(rows):
        if r['index']!=i: raise ValueError('invalid view indices')
        from metric_integrity import verify
        verify(r,source.parent)
        row={'index':i,'camera_to_world':rigid(poses[str(i)]).tolist()}
        for k in ('ply','depth','image'):
            if k=='image' and k not in r: continue
            p=(source.parent/r[k]).resolve()
            if not p.is_file(): raise ValueError(f'missing {k} for view {i}')
            row[k]=str(p)
        K=np.asarray(r['intrinsics'],float)
        if K.shape!=(3,3) or not np.isfinite(K).all() or min(K[0,0],K[1,1])<=0 or not np.allclose(K[2],[0,0,1]): raise ValueError('invalid intrinsics')
        depth=np.load(row['depth'],mmap_mode='r',allow_pickle=False)
        if depth.ndim!=2 or not np.any(np.isfinite(depth)&(depth>0)):
            raise ValueError('invalid metric depth')
        if 'image' in row:
            with Image.open(row['image']) as im:
                if im.size!=depth.shape[::-1]: raise ValueError('image/depth dimensions differ')
        row['intrinsics']=K.tolist()
        for key in ('source_frame','processed_hw','native_hw','requires_geometry_validation','sha256','intrinsics_provenance'):
            if key in r: row[key]=r[key]
        result.append(row)
    manifest={'frame':'metric_camera_z_m','pose_convention':'camera_to_world','anchor':graph['anchor'],'views':result,'requires_independent_validation':True}
    dest=Path(destination); dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=dest.parent,delete=False) as f:
        temp=Path(f.name)
        try: json.dump(manifest,f,indent=2,allow_nan=False)
        except BaseException:
            f.close(); temp.unlink(missing_ok=True); raise
    try: os.replace(temp,dest)
    finally: temp.unlink(missing_ok=True)
    return manifest

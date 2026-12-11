"""Explicit metric candidate fusion; never substitute a relative COLMAP scene."""
import json
from pathlib import Path
import numpy as np
from metric_handoff import transform_vertices
from metric_pose_graph import rigid
from real_view_fusion import select
from spatial_dedup import unique_against
from dataset_transaction import staged_dataset


def fuse_vertices(vertices, views, *, anchor=0):
    if len(vertices)!=len(views) or len(views)<2 or not 0<=anchor<len(views):
        raise ValueError('invalid metric view set')
    if any(v.dtype!=vertices[anchor].dtype for v in vertices):
        raise ValueError('incompatible Gaussian schemas')
    kept=[transform_vertices(vertices[anchor],rigid(views[anchor][2]))]; reports=[]
    for i,local in enumerate(vertices):
        if i==anchor: continue
        v=transform_vertices(local,rigid(views[i][2]))
        p=np.column_stack([v[k] for k in ('x','y','z')])
        masks=select(p,i,views,anchor=anchor)
        candidate=v[masks['keep']]
        before=len(candidate)
        for reference in kept:
            candidate=candidate[unique_against(candidate,reference)]
        kept.append(candidate)
        reports.append({'index':i,**{k:int(m.sum()) for k,m in masks.items()},'spatial_duplicates':before-len(candidate),'output_count':len(candidate)})
    return np.concatenate(kept),reports


def export_candidate(manifest, destination):
    from ply_audit import read_vertices, audit
    from metric_integrity import verify, local_geometry
    path=Path(manifest).resolve(); data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('frame')!='metric_camera_z_m' or data.get('pose_convention')!='camera_to_world':
        raise ValueError('explicit metric frame and pose convention required')
    diagnostics=[]
    rows=data['views']; views=[]; vertices=[]; anchor=int(data.get('anchor',0))
    for i,row in enumerate(rows):
        if row.get('index')!=i: raise ValueError('view indices must be contiguous and ordered')
        verify(row,path.parent)
        source=path.parent/row['ply']
        v,header=read_vertices(source)
        if audit(source)['status']!='passed': raise ValueError('invalid Gaussian PLY')
        vertices.append(v)
        diagnostics.append(dict(index=i,source_elements=header['elements'],**local_geometry(v,np.load(path.parent/row['depth'],mmap_mode='r',allow_pickle=False),np.asarray(row['intrinsics']))))
        views.append((np.load(path.parent/row['depth'],allow_pickle=False),np.asarray(row['intrinsics']),rigid(row['camera_to_world'])))
    fused,counts=fuse_vertices(vertices,views,anchor=anchor)
    report={'local_geometry':diagnostics,'promoted':False,'frame':data['frame'],'anchor':anchor,'anchor_count':len(vertices[anchor]),'output_count':len(fused),'views':counts,'requires_independent_validation':True,'ply':'candidate.ply'}
    with staged_dataset(destination) as stage:
        stage.mkdir()
        from canonical_ply import write
        write(stage/'candidate.ply',fused)
        from metric_colmap import write_candidate
        report['colmap_text_candidate']=write_candidate(stage,rows,views,path.parent,fused=fused)
        (stage/'metric_fusion.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
        (stage/'metric_cameras.json').write_text(json.dumps({'frame':data['frame'],'pose_convention':data['pose_convention'],'views':[{'index':i,'intrinsics':v[1].tolist(),'camera_to_world':v[2].tolist(),'depth_hw':list(v[0].shape)} for i,v in enumerate(views)]},indent=2,allow_nan=False),encoding='utf-8')
    return report

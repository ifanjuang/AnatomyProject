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


def _read_manifest(path):
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('frame')!='metric_camera_z_m' or data.get('pose_convention')!='camera_to_world':
        raise ValueError('explicit metric frame and pose convention required')
    return data


def _load_view(row, root, index):
    from ply_audit import read_vertices, audit
    from metric_integrity import verify
    if row.get('index')!=index:
        raise ValueError('view indices must be contiguous and ordered')
    verify(row,root)
    source=root/row['ply']
    v,header=read_vertices(source)
    if audit(source)['status']!='passed':
        raise ValueError('invalid Gaussian PLY')
    view=(np.load(root/row['depth'],mmap_mode='r',allow_pickle=False),
          np.asarray(row['intrinsics']),rigid(row['camera_to_world']))
    return v,header,view


def inspect_additions(manifest, destination, *, same_pose=False):
    """Audit candidate rows in an already calibrated, static multi-photo set."""
    from PIL import Image
    from camera_contract import intrinsics
    from metric_artifacts import atomic_manifest
    from metric_integrity import digest

    if same_pose is not True:
        raise ValueError('same subject and pose must be explicitly confirmed')
    path = Path(manifest).resolve(strict=True)
    seals = {path: digest(path)}
    data = _read_manifest(path)
    rows = data['views']
    anchor = data.get('anchor', 0)
    if len(rows) < 2 or type(anchor) is not int or not 0 <= anchor < len(rows):
        raise ValueError('at least two views and a valid anchor are required')

    photo_hashes = set()
    source_views = []
    for row in rows:
        for key in ('ply', 'depth', 'image'):
            if key not in row or key not in row.get('sha256', {}):
                raise ValueError('sealed PLY, depth and source photo required for each view')
            source = (path.parent / row[key]).resolve(strict=True)
            sha = row['sha256'][key]
            if digest(source) != sha or seals.setdefault(source, sha) != sha:
                raise ValueError('input seal mismatch')
        photo_sha = row['sha256']['image']
        if photo_sha in photo_hashes:
            raise ValueError('duplicate source photo')
        photo_hashes.add(photo_sha)
        source_views.append(dict(index=row['index'], photo_sha256=photo_sha,
                                 ply_sha256=row['sha256']['ply'], depth_sha256=row['sha256']['depth']))

    output = Path(destination).absolute()
    resolved = output.resolve()
    repo = Path(__file__).resolve().parents[2]
    if output.is_symlink() or any(resolved.is_relative_to(root)
                                 for root in (repo, *(p.parent for p in seals))):
        raise ValueError('output must be outside the repository and input directories')
    if output.exists():
        raise FileExistsError(output)

    views, vertices = [], []
    centers = set()
    for index, row in enumerate(rows):
        v, _, view = _load_view(row, path.parent, index)
        depth, K, pose = view
        if depth.ndim != 2 or not np.any(np.isfinite(depth) & (depth > 0)):
            raise ValueError('each view must contain valid camera-Z depth')
        with Image.open(path.parent / row['image']) as image:
            if image.size != depth.shape[::-1]:
                raise ValueError('photo and depth dimensions differ')
        center = tuple(pose[:3, 3])
        if center in centers:
            raise ValueError('distinct camera centers required for corroboration')
        centers.add(center)
        vertices.append(v)
        views.append((depth, intrinsics(K), pose))

    report = dict(schema='sharp2.metric_addition_audit/1', status='diagnostic_only',
                  frame=data['frame'], anchor=anchor, anchor_count=len(vertices[anchor]),
                  same_pose_asserted=True, corroborating_views_required=1,
                  source_views=source_views, views=[],
                  requires_independent_validation=True, independent_view_validated=False,
                  metric_validated=False, geometry_published=False, F_ready=False,
                  input_sha256={str(source): sha for source, sha in seals.items()})
    with staged_dataset(output) as stage:
        stage.mkdir()
        for index, v in enumerate(vertices):
            if index == anchor:
                continue
            pose = views[index][2]
            local = np.column_stack([v[k] for k in ('x', 'y', 'z')])
            points = local @ pose[:3, :3].T + pose[:3, 3]
            masks = select(points, index, views, anchor=anchor, include_evidence=True)
            # Boolean masks are in original source PLY row order.
            artifact = stage / f'view-{index:04d}.npz'
            np.savez_compressed(artifact, **masks)
            report['views'].append(dict(
                index=index, rows=len(v), masks=artifact.name, masks_sha256=digest(artifact),
                counts={name: int(mask.sum()) for name, mask in masks.items() if mask.dtype == bool},
            ))
        if any(digest(source) != sha for source, sha in seals.items()):
            raise ValueError('inputs changed during diagnostic')
        atomic_manifest(stage / 'report.json', report)
    return report


def export_candidate(manifest, destination):
    from metric_integrity import local_geometry
    path=Path(manifest).resolve(); data=_read_manifest(path)
    diagnostics=[]
    rows=data['views']; views=[]; vertices=[]; anchor=int(data.get('anchor',0))
    for i,row in enumerate(rows):
        v,header,view=_load_view(row,path.parent,i)
        vertices.append(v)
        diagnostics.append(dict(index=i,source_elements=header['elements'],**local_geometry(v,view[0],view[1])))
        views.append(view)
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


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Inspect calibrated multi-photo Gaussian additions.')
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--same-pose', action='store_true', required=True,
                        help='confirm that all views show the same subject and pose')
    args = parser.parse_args()
    inspect_additions(args.manifest, args.output, same_pose=args.same_pose)
    print(args.output / 'report.json')

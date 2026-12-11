"""Explicit camera-pose interchange for future visibility-aware fusion.
Camera convention: +X right, +Y down, +Z forward. Matrices camera-to-world.
No alignment inference or Gaussian fusion is performed by this module.
"""
import json
from pathlib import Path
import numpy as np

def load_views(path):
    path=Path(path).resolve()
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('convention')!='opencv_camera_to_world':
        raise ValueError('Expected opencv_camera_to_world convention')
    views=data['views']; result=[]
    if len(views)<2: raise ValueError('At least two views required')
    for view in views:
        image=(path.parent/view['image']).resolve()
        if not image.is_file(): raise FileNotFoundError(image)
        matrix=np.asarray(view['camera_to_world'],dtype=float)
        if matrix.shape!=(4,4) or not np.isfinite(matrix).all() or not np.allclose(matrix[3],[0,0,0,1]): raise ValueError('Invalid pose')
        r=matrix[:3,:3]
        if not np.allclose(r.T@r,np.eye(3),atol=1e-5) or not np.isclose(np.linalg.det(r),1,atol=1e-5): raise ValueError('Pose rotation must be proper orthonormal')
        focal=float(view['focal_px'])
        if not np.isfinite(focal) or focal<=0: raise ValueError('Invalid focal')
        result.append(dict(image=image,camera_to_world=matrix,focal_px=focal))
    return result

def relative_pose(reference, other):
    return np.linalg.solve(reference['camera_to_world'],other['camera_to_world'])

def transform_points(points, pose):
    return np.asarray(points)@pose[:3,:3].T+pose[:3,3]

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description='Validate known camera poses; no reconstruction'); p.add_argument('manifest'); a=p.parse_args()
    views=load_views(a.manifest)
    for v in views: print(v['image'],relative_pose(views[0],v).tolist())

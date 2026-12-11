"""Conservative metric candidate export; never overwrite a relative VGGT scene."""
import numpy as np
from scipy.spatial.transform import Rotation
from metric_pose_graph import rigid


def transform_vertices(vertices, transform):
    """Standard 3DGS wxyz quaternion, log scales, real SH appearance through degree 3.
    """
    T = rigid(transform)
    names = vertices.dtype.names or ()
    required = ('x','y','z','rot_0','rot_1','rot_2','rot_3','scale_0','scale_1','scale_2')
    if not all(k in names for k in required):
        raise ValueError('unsupported Gaussian schema')
    out = vertices.copy()
    xyz = np.column_stack([vertices[k] for k in required[:3]])
    q = np.column_stack([vertices[k] for k in required[3:7]])
    if not np.isfinite(xyz).all() or not np.isfinite(q).all() or np.any(np.linalg.norm(q,axis=1)<1e-12):
        raise ValueError('invalid Gaussian geometry')
    xyz = xyz @ T[:3,:3].T + T[:3,3]
    q = (Rotation.from_matrix(T[:3,:3]) * Rotation.from_quat(q[:,[1,2,3,0]])).as_quat()[:,[3,0,1,2]]
    for i,k in enumerate(required[:3]): out[k] = xyz[:,i]
    for i,k in enumerate(required[3:7]): out[k] = q[:,i]
    normals = ('nx','ny','nz')
    if all(k in names for k in normals):
        n = np.column_stack([vertices[k] for k in normals]) @ T[:3,:3].T
        for i,k in enumerate(normals): out[k] = n[:,i]
    if not np.allclose(T[:3,:3],np.eye(3),atol=1e-10):
        from sh_rotation import rotate_rest
        rotate_rest(vertices,out,T[:3,:3])
    return out


def reprojection_gate(points_local, pixels, intrinsics, source_pose, target_initial, target_candidate, *, min_points=32, max_error_px=3.0):
    """Independent held-out metric 3D-to-2D correspondences, same pixel grid."""
    p=np.asarray(points_local,float); uv=np.asarray(pixels,float); K=np.asarray(intrinsics,float)
    if p.ndim!=2 or p.shape[1]!=3 or uv.shape!=(len(p),2) or K.shape!=(3,3) or not all(np.isfinite(a).all() for a in (p,uv,K)):
        raise ValueError('invalid reprojection inputs')
    world=p@rigid(source_pose)[:3,:3].T+rigid(source_pose)[:3,3]
    def errors(pose):
        T=np.linalg.inv(rigid(pose)); cam=world@T[:3,:3].T+T[:3,3]; h=cam@K.T
        valid=(cam[:,2]>1e-8)&(h[:,2]>1e-8)
        e=np.full(len(p),np.inf); e[valid]=np.linalg.norm(h[valid,:2]/h[valid,2,None]-uv[valid],axis=1)
        return e
    a,b=errors(target_initial),errors(target_candidate)
    valid=np.isfinite(a)&np.isfinite(b)
    if len(np.unique(uv,axis=0))<min_points or np.linalg.matrix_rank(uv-uv.mean(axis=0))<2 or not valid.all(): return {'accepted':False,'reason':'insufficient_or_invalid_projection'}
    ma,mb=float(np.median(a)),float(np.median(b)); pa,pb=float(np.percentile(a,90)),float(np.percentile(b,90))
    return {'accepted':bool(mb<=ma+1e-6 and pb<=pa+1e-6 and pb<=max_error_px),'before_median_px':ma,'after_median_px':mb,'before_p90_px':pa,'after_p90_px':pb,'count':len(p)}


def transform_ply(source, destination, transform):
    """Publish a standalone standard Gaussian PLY atomically; reject unknown sidecars."""
    from pathlib import Path
    from tempfile import NamedTemporaryFile
    from plyfile import PlyData, PlyElement
    src=Path(source).resolve(); dst=Path(destination).resolve()
    if src==dst: raise ValueError('source and destination must differ')
    ply=PlyData.read(str(src))
    if [e.name for e in ply.elements]!=['vertex']: raise ValueError('unsupported PLY sidecar elements')
    vertices=transform_vertices(ply['vertex'].data,transform)
    dst.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=dst.parent,suffix='.ply',delete=False) as f: tmp=Path(f.name)
    try:
        PlyData([PlyElement.describe(vertices,'vertex')],text=ply.text,byte_order=ply.byte_order,comments=ply.comments,obj_info=ply.obj_info).write(str(tmp))
        check=PlyData.read(str(tmp))['vertex'].data
        try:
            if check.dtype.names!=vertices.dtype.names or len(check)!=len(vertices): raise ValueError('PLY roundtrip failed')
        finally:
            # No mapped output view may survive the atomic replace.
            del check
        tmp.replace(dst)
    finally: tmp.unlink(missing_ok=True)
    return dst

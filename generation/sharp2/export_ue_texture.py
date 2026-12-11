"""Convert a sealed Sharp2 photo-UV diagnostic into a bounded UE exchange asset.
No renderer activation, geometry modification, background densification or NPZ reader in UE.
"""
import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
from metric_integrity import digest
from ply_audit import read_vertices,columns,REQUIRED
from camera_contract import intrinsics,projection_jacobian,resize_crop
from photo_uv import project,native_support
from subject_density_guard import SubjectGuard

MAGIC=b'SPTEX001'
HEADER=struct.Struct('<8s8I32s18d')
ROW_FLOATS=16
MAX_ROWS=2_000_000
MAX_PIXELS=32_000_000
MAX_BYTES=512*1024**2
FILES=('surface.ply','photo.png','photo_uv.npz','support.npz')


def export(source, output):
    source=Path(source).resolve(strict=True); out=Path(output).resolve()
    if out.exists() or out.is_relative_to(source):raise ValueError('new directory outside input required')
    report=json.loads((source/'report.json').read_text(encoding='utf-8'))
    if report.get('schema')!='sharp2.photo_uv/1' or report.get('status')!='diagnostic_complete' or report.get('background_gaussians_added')!=0:raise ValueError('sealed subject-only photo UV report required')
    hashes={name:digest(source/name) for name in FILES}
    if any(report.get('files',{}).get(k)!=v for k,v in hashes.items()) or report.get('input_sha256',{}).get('native_rgb')!=hashes['photo.png']:raise ValueError('source seal mismatch')
    gh,gw=map(int,report['geometry_grid_hw']);ph,pw=map(int,report['photo_hw']);n=int(report['stats']['gaussians'])
    if not 0<n<=MAX_ROWS or min(gh,gw,ph,pw)<1 or max(gh*gw,ph*pw)>MAX_PIXELS or max(gh,gw,ph,pw)>16384:raise ValueError('exchange budget exceeded')
    K=intrinsics(report['geometry_K']);Kp=intrinsics(report['photo_K']);A=resize_crop(np.eye(3),gw/pw,gh/ph)
    if not np.allclose(A@Kp,K,rtol=1e-8,atol=1e-6):raise ValueError('camera grid mismatch')
    v,info=read_vertices(source/'surface.ply',mmap=False)
    if len(v)!=n or tuple(v.dtype.names)!=tuple(REQUIRED) or info['format']!='binary_little_endian' or not np.isfinite(columns(v,REQUIRED)).all():raise ValueError('invalid PLY fallback')
    p=columns(v,['x','y','z']).astype(float);sc=np.exp(columns(v,['scale_0','scale_1','scale_2']).astype(float));q=columns(v,['rot_0','rot_1','rot_2','rot_3']).astype(float)
    if (p[:,2]<=0).any() or not np.isfinite(sc).all() or (sc<=0).any() or (abs(np.linalg.norm(q,axis=1)-1)>.001).any():raise ValueError('invalid PLY geometry')
    with np.load(source/'photo_uv.npz',allow_pickle=False) as m:
        if str(m['schema'].item())!='sharp2.photo_uv.rows/1':raise ValueError('invalid UV schema')
        uv=m['uv_center'];J=m['uv_jacobian'];D=m['tangent_sigma_world'];R=m['frame'];err=m['affine_probe_error_px'];ids=m['source_row'];pixels=m['source_uv_integer']
        if not np.allclose(m['photo_K'],Kp) or not np.allclose(m['grid_from_photo'],A):raise ValueError('UV camera mismatch')
    for a,shape in [(uv,(n,2)),(J,(n,2,2)),(D,(n,3,2)),(R,(n,3,3)),(err,(n,)),(ids,(n,)),(pixels,(n,2))]:
        if a.shape!=shape or not np.isfinite(a).all():raise ValueError('invalid UV rows')
    if ids.dtype.kind not in 'iu' or (ids<0).any() or (np.diff(ids.astype(np.int64))<=0).any() or (err<0).any():raise ValueError('invalid row provenance')
    wh=np.array([pw,ph]);R0=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix()
    if not np.allclose(abs(np.sum(R*R0,axis=1)),1,atol=2e-5) or not np.allclose(np.linalg.det(R),1,atol=2e-5) or not np.allclose(D,R[:,:,:2]*sc[:,None,:2],rtol=3e-5,atol=1e-7):raise ValueError('PLY tangent binding mismatch')
    if not np.allclose(uv,(project(p,Kp)+.5)/wh,rtol=0,atol=2e-6) or not np.allclose(J,projection_jacobian(p,Kp)@D/wh[None,:,None],rtol=1e-4,atol=1e-7) or not np.allclose(project(p,K),pixels,atol=.003,rtol=0):raise ValueError('PLY projection binding mismatch')
    with np.load(source/'support.npz',allow_pickle=False) as s:
        z=s['depth'];core=s['core'];ns=s['native_core'];normals=s['normals_camera'] if 'normals_camera' in s else None
    if z.shape!=(gh,gw) or core.shape!=z.shape or ns.shape!=(ph,pw) or core.dtype!=bool or ns.dtype!=bool or not np.isfinite(z[core]).all() or (z[core]<=0).any() or not core.any() or not ns.any():raise ValueError('invalid texture support')
    if not np.array_equal(ns,native_support(z,core,A,(ph,pw))):raise ValueError('native support mismatch')
    if pixels.dtype.kind not in 'iu' or not SubjectGuard(core.astype(np.float32)).safe(dict(uv=pixels,means=p,scales=sc,quats=q),K).all():raise ValueError('protected subject footprint rejected')
    # Full subject mask only. Keep invalid texels zero, never upload background RGB.
    with Image.open(source/'photo.png') as im:
        if im.size!=(pw,ph) or im.format!='PNG':raise ValueError('photo raster mismatch')
        rgb=np.asarray(im.convert('RGB'))
    rgba=np.zeros((ph,pw,4),np.uint8);rgba[:,:,:3]=np.where(ns[...,None],rgb,0);rgba[:,:,3]=ns.astype(np.uint8)*255
    depth=np.where(core,z,0).astype('<f4');flags=int(normals is not None)
    if normals is not None:
        if normals.shape!=(gh,gw,3):raise ValueError('normal raster mismatch')
        norm=np.linalg.norm(normals,axis=-1);valid=core&np.isfinite(normals).all(-1)&(norm>1e-8)
        normals=np.divide(normals,norm[...,None],out=np.zeros_like(normals,dtype=np.float32),where=valid[...,None]).astype('<f4')
    # Row order is exactly PLY row order (NOT source_row and NOT packed GPU order).
    rows=np.column_stack((p,D[:,:,0],D[:,:,1],uv,J.reshape(n,4),err)).astype('<f4')
    if not np.isfinite(rows).all():raise ValueError('nonfinite packed row')
    size=HEADER.size+rows.nbytes+rgba.nbytes+depth.nbytes+(normals.nbytes if flags else 0)
    if size>MAX_BYTES:raise ValueError('exchange byte budget exceeded')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.sptx-',dir=out.parent) as tmp:
        tmp=Path(tmp);asset=tmp/'asset';asset.mkdir();shutil.copyfile(source/'surface.ply',asset/'surface.ply')
        with (asset/'texture.sptx').open('wb') as f:
            f.write(HEADER.pack(MAGIC,1,HEADER.size,n,ph,pw,gh,gw,flags,bytes.fromhex(hashes['surface.ply']),*Kp.ravel(),*K.ravel()))
            for arr in (rows,rgba,depth,normals):
                if arr is not None:arr.tofile(f)
        if (asset/'texture.sptx').stat().st_size!=size or digest(asset/'surface.ply')!=hashes['surface.ply'] or hashes!={name:digest(source/name) for name in FILES}:raise ValueError('source changed during exchange')
        result=dict(schema='sharp2.sptx/1',status='diagnostic_complete',geometry_published=False,renderer_qualified=False,background_gaussians_added=0,rows=n,photo_hw=[ph,pw],geometry_hw=[gh,gw],normals=bool(flags),bytes=size,source_sha256=hashes,files={k:digest(asset/k) for k in ('surface.ply','texture.sptx')})
        (asset/'texture.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
        if out.exists():raise ValueError('output already exists')
        asset.rename(out)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source');p.add_argument('output');a=p.parse_args();print(json.dumps(export(a.source,a.output),indent=2))

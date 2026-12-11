"""Convert explicit camera-frame pointmaps to the processed RGB grid.
No inferred crop, camera convention, or metric scale.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from metric_integrity import digest


def _convert_native(points, alpha, rgb_shape, rgb_to_map, axes, metres_per_unit, *, normals=None, device='cpu'):
    import torch
    from geometry_sampler import GeometrySampler
    p=np.asarray(points,dtype=np.float32); a=np.asarray(alpha,dtype=np.float32)
    t=np.asarray(rgb_to_map,dtype=np.float64); r=np.asarray(axes,dtype=np.float64)
    if p.ndim!=3 or p.shape[-1]!=3 or a.shape!=p.shape[:2]: raise ValueError('Invalid pointmap/alpha shape')
    if r.shape!=(3,3) or not np.allclose(r@r.T,np.eye(3),atol=1e-6): raise ValueError('Invalid camera axes')
    if not np.isfinite(metres_per_unit) or metres_per_unit<=0: raise ValueError('Invalid metric scale')
    def tensor(x):return torch.as_tensor(np.asarray(x),dtype=torch.float32,device=device)
    pt=tensor(p); at=tensor(a); rt=tensor(r)
    z=(pt@rt[2])*metres_per_unit
    z=torch.where(torch.isfinite(pt).all(-1),z,float('nan'))
    n=None
    if normals is not None:
        if normals.shape!=p.shape:raise ValueError('Normal shape mismatch')
        n=tensor(normals)@rt.T
    sampler=GeometrySampler(z,t,alpha=at,normals=n)
    result=sampler.raster(rgb_shape)
    report=dict(method='native_inverse_z_strict_bilinear_v1',native_hw=list(p.shape[:2]),target_hw=list(rgb_shape),reference_to_native=t.tolist(),device=str(z.device),depth_jump_log=sampler.jump,valid_pixels=int(result['valid'].sum()),rejected_discontinuity_pixels=int((result['supported']&~result['valid']).sum()),materialized=True)
    if n is not None:report['normal_valid_pixels']=int(result['normal_valid'].sum())
    return {k:v.cpu().numpy() for k,v in result.items() if k in ('depth','alpha','normals')},report


def convert(points, alpha, rgb_shape, rgb_to_map, axes, metres_per_unit, *, device='cpu'):
    result,_=_convert_native(points,alpha,rgb_shape,rgb_to_map,axes,metres_per_unit,device=device)
    return result['depth'],result['alpha']


def prepare(raw,image,output,*,reference_K=None,device="cpu"):
    input_hash=digest(raw); image_hash=digest(image)
    with Image.open(image) as im: shape=(im.height,im.width)
    with np.load(raw,allow_pickle=False) as d:
        if str(d['image_sha256'].item())!=image_hash: raise ValueError('Pointmap RGB digest mismatch')
        from source_adapters import sapiens_input_contract
        scale,contract=sapiens_input_contract(d)
        if contract.get('projection_required') and reference_K is None:
            raise ValueError('Native SAPIENS guidance requires reference intrinsics')
        extra={'source_contract':json.dumps(contract,allow_nan=False)}
        if reference_K is not None:
            from pointmap_validation import reprojection_report
            report=reprojection_report(d['points'],d['alpha'],shape,d['rgb_to_map'],d['axes'],reference_K)
            if not report['accepted']:
                raise ValueError('Pointmap reprojection failed: '+json.dumps(report,allow_nan=False))
            extra['reprojection_report']=json.dumps(report,allow_nan=False)
            extra['reference_intrinsics']=np.asarray(reference_K,dtype=np.float64)
        normals=None
        if 'normals' in d:
            if str(d['normal_convention'].item())!='pointmap_xyz': raise ValueError('Explicit pointmap normal convention required')
            normals=d['normals']
        result,sampling=_convert_native(d['points'],d['alpha'],shape,d['rgb_to_map'],d['axes'],scale,normals=normals,device=device)
        z,a=result['depth'],result['alpha']
        extra['sampling_report']=json.dumps(sampling,allow_nan=False)
        if normals is not None:extra.update(normals=result['normals'],normal_convention='camera_xyz_aligned')
    if digest(raw)!=input_hash or digest(image)!=image_hash: raise ValueError('Pointmap or RGB changed during preparation')
    output=Path(output);
    if output.resolve() in (Path(raw).resolve(),Path(image).resolve()): raise ValueError('Cannot overwrite source artifact')
    tmp=output.with_name(output.name+'.tmp.npz')
    np.savez_compressed(tmp,depth=z,alpha=a,image_sha256=image_hash,convention='camera_z_m_aligned',source_sha256=input_hash,**extra); tmp.replace(output)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('raw'); p.add_argument('image'); p.add_argument('output'); p.add_argument('--focal-px',type=float); p.add_argument('--device',default='cpu',choices=['cpu','cuda']); a=p.parse_args()
    K=None
    if a.focal_px is not None:
        from camera_contract import intrinsics
        with Image.open(a.image) as im: K=intrinsics(a.focal_px,(im.height,im.width))
    prepare(a.raw,a.image,a.output,reference_K=K,device=a.device)

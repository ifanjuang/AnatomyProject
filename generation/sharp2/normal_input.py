"""Load optional, explicitly aligned camera-space geometric normals.

Compatible with prepared sapiens_guidance NPZ. Encoded RGB/tangent-space
material normal maps are deliberately not accepted.
"""
from pathlib import Path
import numpy as np
from metric_integrity import digest


def load_aligned_normals(path,image,shape):
    path=Path(path); source_hash=digest(path); image_hash=digest(image)
    with np.load(path,allow_pickle=False) as data:
        if str(data['normal_convention'].item())!='camera_xyz_aligned':
            raise ValueError('explicit camera_xyz_aligned normal convention required')
        if str(data['image_sha256'].item())!=image_hash:
            raise ValueError('normal map RGB digest mismatch')
        n=data['normals']
        if n.shape!=(*shape,3) or n.dtype.kind!='f':
            raise ValueError('normal map must use aligned floating XYZ vectors')
        n=np.asarray(n,dtype=np.float32)
        # Do not silently interpret an encoded [0,1] map as signed vectors.
        # The explicit convention is authoritative; require near-unit vectors.
        length=np.linalg.norm(n,axis=-1)
        valid=np.isfinite(n).all(-1)&np.isfinite(length)&(np.abs(length-1)<=.05)
        if 'alpha' in data:
            a=data['alpha']
            if a.shape!=shape or not np.isfinite(a).all() or np.any((a<0)|(a>1)):
                raise ValueError('invalid normal map alpha')
            valid &= a>.8
        n=np.divide(n,length[...,None],out=np.zeros_like(n),where=valid[...,None]); n[~valid]=np.nan
        source=str(data['normal_source'].item()) if 'normal_source' in data else 'external_aligned'
        uncertainty=None
        if 'uncertainty' in data:
            u=data['uncertainty']
            if u.shape!=shape or u.dtype.kind!='f':raise ValueError('invalid normal uncertainty map')
            u=np.asarray(u,dtype=np.float32)
            uncertainty=np.where(valid&np.isfinite(u)&(u>=0),u,np.nan)
        details={}
        if 'normal_processing_resolution' in data:details['processing_resolution']=int(data['normal_processing_resolution'].item())
        if 'normal_revision' in data:details['revision']=str(data['normal_revision'].item())
    if digest(path)!=source_hash or digest(image)!=image_hash: raise ValueError('normal map or source changed during reading')
    return n,uncertainty,dict(source=source,path=str(path.resolve()),sha256=source_hash,image_sha256=image_hash,valid_fraction=float(valid.mean()),convention='camera_xyz_aligned',uncertainty='raw_model_output' if uncertainty is not None else 'unavailable',**details)

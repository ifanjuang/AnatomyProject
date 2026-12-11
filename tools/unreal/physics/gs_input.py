"""Geometry-only input for offline calibration; source-order OpenCV meters.
Use Sharp native tensors or the existing plyfile parser, never guess a camera.
"""
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import torch


@dataclass(frozen=True)
class Geometry:
    means: torch.Tensor
    quats: torch.Tensor
    scales: torch.Tensor
    opacities: torch.Tensor
    K: torch.Tensor
    source_hw: tuple


def geometry(means, quats, scales, opacities, K, source_hw):
    """Linear scales/opacity, WXYZ. Accept one scene, not a batch of scenes."""
    if not all(isinstance(a, torch.Tensor) for a in (means, quats, scales, opacities)):
        raise ValueError('Expected native tensors')
    if means.ndim == 3 and means.shape[0] == 1:
        means, quats, scales, opacities = (a.squeeze(0) for a in (means, quats, scales, opacities))
    if means.ndim != 2:
        raise ValueError('Expected single-scene centers')
    n = len(means)
    if not n or means.shape != (n,3) or quats.shape != (n,4) or scales.shape != (n,3) or opacities.shape != (n,):
        raise ValueError('Invalid single-scene shapes')
    if not all(a.device == means.device and a.is_floating_point() for a in (means,quats,scales,opacities)):
        raise ValueError('Expected floating tensors on one device')
    p,q,s,a = (v.detach().to(dtype=torch.float32).contiguous() for v in (means,quats,scales,opacities))
    norm = torch.linalg.vector_norm(q,dim=1,keepdim=True)
    if not all(bool(torch.isfinite(v).all()) for v in (p,q,s,a,norm)) or bool((norm <= 1e-8).any()) or bool((s<=0).any()) or bool(((a<0)|(a>1)).any()):
        raise ValueError('Invalid decoded geometry')
    k = torch.as_tensor(K,device=p.device,dtype=torch.float32)
    if k.shape!=(3,3) or not bool(torch.isfinite(k).all()):
        raise ValueError('Invalid pinhole intrinsics')
    expected=torch.eye(3,device=k.device,dtype=k.dtype)
    expected[0,0],expected[1,1]=k[0,0],k[1,1]
    expected[:2,2]=k[:2,2]
    if k[0,0]<=0 or k[1,1]<=0 or not torch.allclose(k,expected,rtol=0,atol=1e-7):
        raise ValueError('Invalid pinhole intrinsics')
    if len(source_hw)!=2 or not all(isinstance(v,(int,np.integer)) and not isinstance(v,bool) and v>=2 for v in source_hw):
        raise ValueError('Explicit source image dimensions required')
    return Geometry(p,q/norm,s,a,k,tuple(map(int,source_hw)))


def native(gaussians, K, source_hw):
    """Official Sharp Gaussians3D: already activated, do not exp/sigmoid again."""
    return geometry(gaussians.mean_vectors,gaussians.quaternions,
                    gaussians.singular_values,gaussians.opacities,K,source_hw)


def decode_elements(elements, *, K=None, source_hw=None, camera_local_meters=False):
    """Mapping element name -> structured NumPy data from plyfile.
    Caller must attest camera-local OpenCV meters. Generic PLY does not prove it.
    Embedded camera metadata, when present, must agree with explicit metadata.
    """
    if camera_local_meters is not True:
        raise ValueError('Explicit camera-local metric convention required')
    def field(name):
        d=elements[name]
        if d.dtype.names is None or name not in d.dtype.names:
            raise ValueError('Invalid metadata element: '+name)
        return np.asarray(d[name],dtype=np.float64).reshape(-1)
    if 'extrinsic' in elements:
        ext=field('extrinsic')
        if ext.size!=16 or not np.allclose(ext.reshape(4,4),np.eye(4),rtol=0,atol=1e-7):
            raise ValueError('Nonidentity or legacy extrinsics require explicit preprocessing')
    v=elements['vertex']; n=len(v)
    if 'frame' in elements:
        frame=field('frame')
        if not np.array_equal(frame,[1,n]):
            raise ValueError('Expected single-frame PLY')
    if 'intrinsic' in elements or 'image_size' in elements:
        if 'intrinsic' not in elements or 'image_size' not in elements:
            raise ValueError('Incomplete/legacy camera metadata; preprocess explicitly')
        intr=field('intrinsic'); size=field('image_size')
        if intr.size!=9 or size.size!=2 or not np.isfinite(size).all() or np.any(size<2) or np.any(size!=np.floor(size)):
            raise ValueError('Invalid embedded camera')
        intr=intr.reshape(3,3); hw=(int(size[1]),int(size[0]))
        if K is not None and not np.allclose(np.asarray(K),intr,rtol=1e-6,atol=1e-5):
            raise ValueError('Explicit and embedded intrinsics disagree')
        if source_hw is not None and tuple(source_hw)!=hw:
            raise ValueError('Explicit and embedded dimensions disagree')
        K,source_hw=intr,hw
    if K is None or source_hw is None:
        raise ValueError('Missing camera; no implicit defaults')
    def columns(names):
        if v.dtype.names is None or any(k not in v.dtype.names or v.dtype[k].kind!='f' for k in names):
            raise ValueError('Missing or non-floating Gaussian property')
        return torch.from_numpy(np.stack([v[k] for k in names],axis=1).astype(np.float32))
    p=columns(('x','y','z')); q=columns(tuple(f'rot_{i}' for i in range(4)))
    s=columns(tuple(f'scale_{i}' for i in range(3))); a=columns(('opacity',))[:,0]
    if not bool(torch.isfinite(s).all()) or bool(torch.isnan(a).any()):
        raise ValueError('Invalid encoded scale or opacity')
    return geometry(p,q,s.exp(),a.sigmoid(),K,source_hw)


def load_ply(path, **metadata):
    """Optional offline parser already used by official ML-SHARP."""
    from plyfile import PlyData
    data=PlyData.read(str(Path(path)),mmap='r')
    return decode_elements({e.name:e.data for e in data.elements},**metadata)

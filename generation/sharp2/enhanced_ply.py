"""Strict single-frame SHARP PLY 1.5.0 bridge (reviewed upstream aed6527).
No SHARP import required. Internal linear RGB; native export sRGB DC.
Unknown metadata/attributes are rejected, not stripped.
"""
from pathlib import Path
import numpy as np
from ply_audit import read_vertices, audit
from refine_direct import sh_from_rgb
from gaussian_store import GaussianStore

META = [('extrinsic',16,'float','<f4'),('intrinsic',9,'float','<f4'),('image_size',2,'uint','<u4'),('frame',2,'int','<i4'),('disparity',2,'float','<f4'),('color_space',1,'uchar','u1'),('version',3,'uchar','u1')]
VERTEX='x y z f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'.split()

def to_linear(x):
    x=np.asarray(x,dtype=np.float32)
    if not np.isfinite(x).all() or np.any((x<0)|(x>1)): raise ValueError('invalid sRGB')
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4).astype(np.float32)

def to_srgb(x):
    x=np.asarray(x,dtype=np.float32)
    if not np.isfinite(x).all() or np.any((x<0)|(x>1)): raise ValueError('invalid linear RGB')
    return np.clip(np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055),0,1).astype(np.float32)

def header(n):
    lines=['ply','format binary_little_endian 1.0',f'element vertex {n}',*[f'property float {k}' for k in VERTEX]]
    for key,count,kind,_ in META: lines.extend([f'element {key} {count}',f'property {kind} {key}'])
    return ('\n'.join(lines)+'\nend_header\n').encode('ascii')

def inspect(path,f,width,height,*,mmap=True):
    """Verify exact known schema, camera and color-space before interpreting rows."""
    v,h=read_vertices(path,mmap=mmap)
    if h['format']!='binary_little_endian' or not h['exact_length_checked'] or tuple(v.dtype.names)!=tuple(VERTEX): raise ValueError('unsupported SHARP vertices')
    # Match the reviewed writer, allowing CRLF; do not strip unknown metadata.
    with Path(path).open('rb') as stream:
        raw=[]
        while True:
            line=stream.readline(65537)
            if not line or len(line)>65536: raise ValueError('invalid SHARP header')
            line=line.rstrip(b'\r\n')
            raw.append(line)
            if line==b'end_header':break
        if b'\n'.join(raw)+b'\n'!=header(len(v)): raise ValueError('unknown SHARP PLY schema')
        # The exact header above guarantees the vertex element comes first.
        # Do not rely on memmap.offset: detached validation uses a plain array.
        stream.seek(v.nbytes,1)
        m={k:np.fromfile(stream,dtype=dt,count=n) for k,n,_,dt in META}
    expected=np.array([[f,0,width/2],[0,f,height/2],[0,0,1]],np.float32)
    if not np.array_equal(m['extrinsic'],np.eye(4,dtype=np.float32).ravel()) or not np.allclose(m['intrinsic'].reshape(3,3),expected,rtol=1e-6,atol=1e-5):raise ValueError('SHARP camera mismatch')
    if m['image_size'].tolist()!=[width,height] or m['frame'].tolist()!=[1,len(v)] or m['version'].tolist()!=[1,5,0] or m['color_space'].tolist()!=[0]:raise ValueError('unsupported SHARP metadata')
    if not np.isfinite(m['disparity']).all() or np.any(m['disparity']<=0): raise ValueError('invalid SHARP disparity')
    return v,m

def write(path,state,f,width,height,*,source_vertices=None,original_state=None):
    GaussianStore.validate(state)
    if np.any(state['means'][:,2]<=0):raise ValueError('non-exportable SHARP depth')
    if (source_vertices is None)!=(original_state is None):raise ValueError('incomplete source state')
    if source_vertices is not None:
        GaussianStore.validate(original_state)
        if len(source_vertices)!=len(original_state['ids']) or not np.array_equal(original_state['ids'],np.arange(len(source_vertices))):raise ValueError('invalid native row identity')
    # Saturated original opacity may be non-invertible in FP32, even with a finite
    # PLY logit. Preserve its exact encoded value for unchanged surviving IDs.
    old_count=0 if source_vertices is None else len(source_vertices)
    old=state['ids']<old_count
    safe=np.ones(len(old),bool)
    if old.any():safe[old]=state['opacities'][old]!=original_state['opacities'][state['ids'][old]]
    if np.any(safe&((state['opacities']<=0)|(state['opacities']>=1))):raise ValueError('non-exportable new or modified SHARP opacity')
    n=len(state['ids']); path=Path(path); tmp=path.with_suffix('.partial.ply')
    if path.exists():raise FileExistsError(path)
    meta=[np.eye(4).ravel(),[f,0,width/2,0,f,height/2,0,0,1],[width,height],[1,n],np.quantile(1/state['means'][:,2],[.1,.9]),[0],[1,5,0]]
    # Exclusive temp creation; never remove a preexisting file belonging to another writer.
    with tmp.open('xb') as stream:
        try:
            stream.write(header(n))
            for i in range(0,n,65536):
                sl=slice(i,i+65536); o=state['opacities'][sl].copy(); o[~safe[sl]]=.5
                a=np.concatenate([state['means'][sl],sh_from_rgb(to_srgb(state['colors'][sl])),(np.log(o)-np.log1p(-o))[:,None],np.log(state['scales'][sl]),state['quats'][sl]],axis=1).astype('<f4')
                # Preserve source bytes of each unmodified attribute block, not
                # merely its decoded approximation after log/exp or gamma.
                if old[sl].any():
                    rows=np.flatnonzero(old[sl]); ids=state['ids'][sl][rows]
                    for key,left,right in [('means',0,3),('colors',3,6),('opacities',6,7),('scales',7,10),('quats',10,14)]:
                        same=state[key][sl][rows]==original_state[key][ids]
                        if same.ndim==2:same=same.all(1)
                        ix=rows[same]; src=ids[same]
                        for k in range(left,right):a[ix,k]=source_vertices[VERTEX[k]][src]
                a.tofile(stream)
            for val,(_,_,_,dt) in zip(meta,META):np.asarray(val,dtype=dt).tofile(stream)
        except BaseException:
            stream.close();tmp.unlink(missing_ok=True);raise
    try:
        inspect(tmp,f,width,height,mmap=False)
        if audit(tmp,mmap=False)['status']!='passed':raise ValueError('invalid SHARP candidate')
        tmp.rename(path)
    finally:tmp.unlink(missing_ok=True)


def write_similarity(source,dest,f,width,height,scale):
    """Export positive camera-centred XYZ similarity, preserving all other bytes.

    This is an A/B candidate, not an independently calibrated reconstruction.
    Reuses the strict native schema and detached Windows-safe validation.
    Covariance scales change by s, log-scales by log(s), rotations stay fixed.
    """
    import math
    source,dest=Path(source),Path(dest)
    if not math.isfinite(scale) or scale<=0:raise ValueError('invalid similarity scale')
    if source.resolve()==dest.resolve() or dest.exists():raise FileExistsError(dest)
    vertices,meta=inspect(source,f,width,height,mmap=False)
    if audit(source,mmap=False)['status']!='passed':raise ValueError('invalid native source')
    # Detached source rows, never mutate the original PLY or reinterpret color.
    for key in ('x','y','z'):vertices[key]*=scale
    for key in ('scale_0','scale_1','scale_2'):vertices[key]+=math.log(scale)
    if any(not np.isfinite(vertices[key]).all() for key in VERTEX) or np.any(vertices['z']<=0):
        raise ValueError('invalid similarity candidate')
    meta['disparity']=np.quantile(1/vertices['z'],[.1,.9]).astype('<f4')
    tmp=dest.with_suffix('.partial.ply')
    with tmp.open('xb') as stream:
        try:
            stream.write(header(len(vertices)));vertices.tofile(stream)
            for k,_,_,dt in META:np.asarray(meta[k],dtype=dt).tofile(stream)
        except BaseException:
            stream.close();tmp.unlink(missing_ok=True);raise
    try:
        inspect(tmp,f,width,height,mmap=False)
        if audit(tmp,mmap=False)['status']!='passed':raise ValueError('invalid similarity PLY')
        if dest.exists():raise FileExistsError(dest)
        tmp.rename(dest)
    finally:tmp.unlink(missing_ok=True)

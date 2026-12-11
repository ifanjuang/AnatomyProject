"""Offline diagnostics for Gaussian PLY files. Never imports a LichtFeld module."""
import argparse
import json
from pathlib import Path
import numpy as np

REQUIRED = 'x y z f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'.split()
TYPES = {'char':'i1','uchar':'u1','short':'i2','ushort':'u2','int':'i4','uint':'u4','float':'f4','double':'f8',
         'int8':'i1','uint8':'u1','int16':'i2','uint16':'u2','int32':'i4','uint32':'u4','float32':'f4','float64':'f8'}


def read_vertices(path, *, mmap=True):
    """Read vertices; use mmap=False when a caller may delete/rename the file.

    An exception traceback can retain a mapped array even after the reader
    returns or raises. Windows then refuses to unlink the underlying file.
    The detached mode owns its data and closes the stream before returning.
    """
    path=Path(path)
    with path.open('rb') as f:
        if f.readline().strip()!=b'ply': raise ValueError('Not a PLY file')
        elements=[]; fmt=None; total=4; complex_layout=False
        while True:
            raw=f.readline(65537); total+=len(raw)
            if not raw or total>1024*1024: raise ValueError('Invalid or excessive PLY header')
            t=raw.decode('ascii').split()
            if not t: continue
            if t[0]=='end_header': break
            if t[0]=='format': fmt=t[1]
            elif t[0]=='element':
                count=int(t[2]);
                if count<0: raise ValueError('Negative element count')
                elements.append((t[1],count,[]))
            elif t[0]=='property':
                if not elements: raise ValueError('Property before element')
                if len(t)!=3 or t[1] not in TYPES: complex_layout=True
                else: elements[-1][2].append((t[2],TYPES[t[1]]))
        start=f.tell()
    if fmt not in ('binary_little_endian','binary_big_endian') or complex_layout:
        try: from plyfile import PlyData
        except ImportError as e: raise ValueError('PLY layout requires installed plyfile') from e
        data=PlyData.read(str(path),mmap='r' if mmap else False)
        return data['vertex'].data, {'format':fmt,'elements':[x.name for x in data.elements], 'exact_length_checked':False}
    endian='<' if fmt=='binary_little_endian' else '>'
    vertex=None; offset=start
    for name,count,props in elements:
        dtype=np.dtype([(n,endian+t) for n,t in props]); size=count*dtype.itemsize
        if name=='vertex':
            if vertex is not None: raise ValueError('Duplicate vertex element')
            vertex=(offset,count,dtype)
        offset+=size
    if offset!=path.stat().st_size: raise ValueError(f'PLY byte length mismatch: expected {offset}, got {path.stat().st_size}')
    if vertex is None or vertex[1]==0: raise ValueError('No vertices')
    pos,count,dtype=vertex
    if mmap:
        vertices=np.memmap(path,dtype=dtype,mode='r',offset=pos,shape=(count,))
    else:
        with path.open('rb') as stream:
            stream.seek(pos)
            vertices=np.fromfile(stream,dtype=dtype,count=count)
        if len(vertices)!=count:raise ValueError('PLY vertex data truncated during read')
    return vertices, {'format':fmt,'elements':[x[0] for x in elements],'exact_length_checked':True}


def columns(v,names): return np.stack([v[n] for n in names],axis=-1).astype(np.float32)


def audit(path, *, mmap=True):
    v,header=read_vertices(path,mmap=mmap); names=v.dtype.names or ()
    missing=sorted(set(REQUIRED)-set(names))
    if missing: raise ValueError('Missing Gaussian fields: '+', '.join(missing))
    if not len(v): raise ValueError('No vertices')
    result={'file':str(path),'vertices':len(v),'bytes':Path(path).stat().st_size,**header,'fields':list(names)}
    counts={'nonfinite':0,'bad_quaternion':0,'nonunit_quaternion':0,'invalid_scale':0,'nonpositive_z':0}
    lo=np.full(3,np.inf); hi=np.full(3,-np.inf); scale_lo=float('inf'); scale_hi=0.
    for start in range(0,len(v),65536):
        a=v[start:start+65536]; xyz=columns(a,('x','y','z')); q=columns(a,('rot_0','rot_1','rot_2','rot_3')); logs=columns(a,('scale_0','scale_1','scale_2'))
        # Include higher SH coefficients, if present. Ignore non-Gaussian metadata fields.
        numeric=columns(a,[*REQUIRED,*[n for n in names if n.startswith('f_rest_')]])
        finite=np.isfinite(numeric).all(axis=1); counts['nonfinite']+=int((~finite).sum())
        norms=np.linalg.norm(q.astype(np.float64),axis=1); counts['bad_quaternion']+=int((~np.isfinite(norms)|(norms<1e-8)).sum()); counts['nonunit_quaternion']+=int((np.abs(norms-1)>.01).sum())
        with np.errstate(over='ignore',under='ignore',invalid='ignore'): scales=np.exp(logs)
        counts['invalid_scale']+=int((~(np.isfinite(scales)&(scales>0)).all(axis=1)).sum())
        good=xyz[np.isfinite(xyz).all(axis=1)]
        if len(good): lo=np.minimum(lo,good.min(0)); hi=np.maximum(hi,good.max(0))
        good_s=scales[np.isfinite(scales)&(scales>0)]
        if len(good_s): scale_lo=min(scale_lo,float(good_s.min())); scale_hi=max(scale_hi,float(good_s.max()))
        counts['nonpositive_z']+=int((xyz[:,2]<=0).sum())
    result.update(counts,xyz_min=lo.tolist() if np.isfinite(lo).all() else None,xyz_max=hi.tolist() if np.isfinite(hi).all() else None,scale_min=scale_lo if np.isfinite(scale_lo) else None,scale_max=scale_hi)
    result['status']='invalid' if any(counts[n] for n in ('nonfinite','bad_quaternion','invalid_scale')) else 'passed'
    return result


def main():
    p=argparse.ArgumentParser(); p.add_argument('path',type=Path); p.add_argument('--output',type=Path); a=p.parse_args()
    paths=sorted(a.path.rglob('*.ply')) if a.path.is_dir() else [a.path]
    results=[]
    for path in paths:
        try: results.append(audit(path))
        except Exception as e: results.append({'file':str(path),'status':'error','error':str(e)})
    result={'status':'passed' if results and all(r['status']=='passed' for r in results) else 'failed','files':results}
    text=json.dumps(result,indent=2,allow_nan=False); print(text)
    if a.output: a.output.write_text(text,encoding='utf-8')
    return 0 if result['status']=='passed' else 1

if __name__=='__main__': raise SystemExit(main())

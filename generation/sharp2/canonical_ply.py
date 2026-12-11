"""Write standalone scalar Gaussian PLY, without stale local camera metadata."""
import numpy as np
from ply_audit import read_vertices


def write(path, vertices):
    names=vertices.dtype.names or ()
    if not names or not len(vertices): raise ValueError('empty Gaussian schema')
    if any(vertices.dtype[n].kind!='f' or vertices.dtype[n].ndim for n in names):
        raise ValueError('unsupported nonfloat Gaussian property')
    dtype=np.dtype([(n,'<f4') for n in names]); data=vertices.astype(dtype)
    if any(not np.isfinite(data[n]).all() for n in names): raise ValueError('nonfinite Gaussian property')
    with open(path,'wb') as f:
        f.write(('ply\nformat binary_little_endian 1.0\nelement vertex '+str(len(data))+'\n'+''.join('property float '+n+'\n' for n in names)+'end_header\n').encode('ascii'))
        data.tofile(f)
    check,_=read_vertices(path)
    if len(check)!=len(data) or check.dtype!=dtype: raise ValueError('PLY roundtrip failed')

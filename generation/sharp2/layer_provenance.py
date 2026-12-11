"""Explicit native provenance; flattened order is never guessed."""
import numpy as np


def native_ids(count, *, grid_shape=None, layout=None):
    if not isinstance(count, (int, np.integer)) or count < 0:
        raise ValueError('invalid count')
    if grid_shape is None and layout is None:
        return None
    if grid_shape is None or layout not in ('LHW', 'HWL'):
        raise ValueError('explicit native layout and shape required')
    if len(grid_shape)!=3 or any(not isinstance(x,(int,np.integer)) or x<=0 for x in grid_shape):
        raise ValueError('invalid grid shape')
    l,h,w=map(int,grid_shape)
    if l*h*w!=count: raise ValueError('native grid count mismatch')
    ids=np.arange(count,dtype=np.int64)
    if layout=='LHW':
        layer=ids//(h*w); pixel=ids%(h*w)
    else:
        layer=ids%l; pixel=ids//l
    return np.stack((layer,pixel//w,pixel%w),axis=1)

import numpy as np
import pytest
from types import SimpleNamespace
from raster_backend import RasterBackend
from render_metrics import measure

def test_adapter():
    def raster(m,q,s,o,c,v,k,w,h,packed=True):
        return np.zeros((1,h,w,3)),np.zeros((1,h,w,1)),{}
    b=RasterBackend(SimpleNamespace(rasterization=raster,__version__='1.5.3'))
    args=[None]*7+[4,3]
    assert b(*args,packed=True)[0].shape==(1,3,4,3)
    assert not b.capabilities()['cuda_verified']
    with pytest.raises(RuntimeError): b(*args,unknown=True)

def test_metrics():
    rgb=np.zeros((3,4,3)); a=np.ones((3,4)); m=a.astype(bool)
    d=a.copy(); d[0]=0
    r=measure(rgb,a,rgb,m,depth=d,target_depth=a)
    assert r['mse']==0 and r['gradient_mae']==0 and r['depth_valid_fraction']==pytest.approx(2/3)
    with pytest.raises(ValueError): measure(rgb,a,rgb,~m)

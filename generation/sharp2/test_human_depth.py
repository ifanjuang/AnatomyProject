import numpy as np
import pytest
from human_depth import fuse,load_guidance
from metric_integrity import digest

def test_identity_and_background():
    d=np.ones((80,80),np.float32)*2; a=np.zeros_like(d); a[10:70,10:70]=1
    o,r=fuse(d,d*3,a); np.testing.assert_allclose(o,d); assert r['relative_scale']==pytest.approx(1/3)
    h=d.copy(); h[20:40,20:40]=2.4
    o,r=fuse(d,h,a); assert o[30,30]>2; np.testing.assert_array_equal(o[a==0],d[a==0]); assert r['max_log_correction']<=.23

def test_invalid_and_contract(tmp_path):
    d=np.ones((30,30)); p=tmp_path/'rgb'; p.write_bytes(b'RGB'); q=tmp_path/'g.npz'
    np.savez(q,depth=d,alpha=d,image_sha256=digest(p),convention='camera_z_m_aligned')
    load_guidance(q,p,d); p.write_bytes(b'changed')
    with pytest.raises(ValueError,match='digest'): load_guidance(q,p,d)
    with pytest.raises(ValueError): fuse(d,d[:2],d)
    with pytest.raises(ValueError): fuse(d,d,np.zeros_like(d))

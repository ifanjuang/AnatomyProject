import numpy as np
import pytest
from canonical_ply import write
from ply_audit import read_vertices
from metric_integrity import digest,verify,local_geometry


def test_binary_roundtrip(tmp_path):
    a=np.zeros(2,dtype=[('x','f4'),('y','f4'),('z','f4')]); a['z']=2
    p=tmp_path/'a.ply'; write(p,a)
    b,_=read_vertices(p, mmap=False); np.testing.assert_array_equal(a,b)
    assert local_geometry(b,np.full((3,3),2.),np.eye(3))['matching']==2
    row={'ply':'a.ply','sha256':{'ply':digest(p)}}; verify(row,tmp_path)
    p.write_bytes(b'changed')
    with pytest.raises(ValueError,match='digest mismatch'): verify(row,tmp_path)

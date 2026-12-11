import numpy as np
import pytest
from metric_fusion_export import fuse_vertices

def vertices(z):
    v=np.zeros(1,dtype=[(k,'f4') for k in ('x','y','z','rot_0','rot_1','rot_2','rot_3','scale_0','scale_1','scale_2')]);v['z']=z;v['rot_0']=1;return v

def view(z): return (np.full((5,5),z),np.array([[10,0,2],[0,10,2],[0,0,1.]]),np.eye(4))

def test_fusion_preserves_anchor_and_adds_supported_surface():
    a=vertices(2); b=vertices(3); c=vertices(3)
    out,r=fuse_vertices([a,b,c],[view(2),view(3),view(3)])
    assert out[0]==a[0]; assert len(out)==2; assert r[0]['keep']==1

def test_two_view_unconfirmed_not_added():
    out,r=fuse_vertices([vertices(2),vertices(3)],[view(2),view(3)])
    assert len(out)==1 and r[0]['hypothesis']==1

def test_schema_mismatch():
    with pytest.raises(ValueError): fuse_vertices([vertices(2),np.zeros(1)],[view(2),view(3)])

import numpy as np
import pytest
from layer_provenance import native_ids
from footprint_guard import inspect

def test_layouts():
    assert native_ids(8) is None
    assert native_ids(8,grid_shape=(2,2,2),layout='LHW')[4].tolist()==[1,0,0]
    assert native_ids(8,grid_shape=(2,2,2),layout='HWL')[1].tolist()==[1,0,0]
    with pytest.raises(ValueError): native_ids(7,grid_shape=(2,2,2),layout='LHW')

def test_footprint():
    d=np.ones((41,41)); d[:,21:]=2
    k=np.array([[100,0,20],[0,100,20],[0,0,1]])
    p=np.array([[0,0,1],[-.12,0,1],[.2,0,1],[0,0,-1]])
    c=np.tile(np.eye(3)*.0004,(4,1,1))
    s,_=inspect(p,c,d,k,batch=1)
    assert s.tolist()==['discontinuity','continuous','unsupported','invalid']
    assert np.array_equal(s,inspect(p,c,d,k,batch=100)[0])

def test_hole_and_invalid_covariance():
    d=np.ones((21,21)); d[10,10]=np.nan
    k=np.array([[100,0,10],[0,100,10],[0,0,1]])
    p=np.array([[0,0,1],[0,0,1]])
    c=np.array([np.eye(3)*.0001,-np.eye(3)])
    assert inspect(p,c,d,k)[0].tolist()==['unsupported','invalid']

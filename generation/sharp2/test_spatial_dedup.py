import numpy as np
from spatial_dedup import unique_against
from test_metric_fusion_export import vertices

def test_exact_duplicate():
    a=vertices(2)
    assert not unique_against(a,a)[0]

def test_distinct_position():
    assert unique_against(vertices(2),vertices(3))[0]

def test_crossing_thin_surfaces():
    a=vertices(2); a['scale_0']=-6
    b=a.copy(); b['rot_0']=b['rot_3']=np.sqrt(.5)
    assert unique_against(a,b)[0]

def test_different_appearance():
    a=np.zeros(1,dtype=vertices(2).dtype.descr+[('f_dc_0','f4'),('f_dc_1','f4'),('f_dc_2','f4')]); a['rot_0']=1
    b=a.copy(); b['f_dc_0']=1
    assert unique_against(a,b)[0]

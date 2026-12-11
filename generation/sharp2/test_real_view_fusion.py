import numpy as np
import pytest
from real_view_fusion import select, classify_metric
K=np.array([[10,0,2],[0,10,2],[0,0,1.]])
T=np.eye(4)
def view(z): return (np.full((5,5),z),K,T)
def test_partition():
    p=np.array([[0,0,2],[0,0,3],[0,0,1],[0,0,4.]])
    r=select(p,1,[view(2),view(3),view(3)],chunk=1)
    assert r['keep'].tolist()==[False,True,False,False]
    assert r['contradiction'].tolist()==[True,False,True,False]
    assert r['source_invalid'][-1]
    assert np.all(sum(x.astype(int) for x in r.values())==1)
def test_two_views_hypothesis_and_duplicate():
    p=np.array([[0,0,3.]])
    assert select(p,1,[view(2),view(3)])['hypothesis'][0]
    assert select(p,1,[view(3),view(3)])['duplicate'][0]
def test_intrinsics_and_pose():
    t=T.copy(); t[0,3]=1
    assert classify_metric([[1,0,2]],*view(2)[:2],t)[0]==1
    with pytest.raises(ValueError): classify_metric([[1,0,2]],view(2)[0],K,np.diag([2,2,2,1]))

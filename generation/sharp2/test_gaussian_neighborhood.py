import numpy as np
import pytest
from gaussian_neighborhood import neighborhood,root_ids,child_ids

def test_layers_and_anisotropy():
    p=np.array([[0,0,0],[2,0,0],[0,2,0],[.1,0,0]])
    c=np.tile(np.diag([1,.01,.01]),(4,1,1))
    a,b,q,r=next(neighborhood(p,c,layers=[0,0,0,1]))
    assert np.any((a==0)&(b==1)&(r==0))
    assert np.any((a==0)&(b==3)&(r==1))
    assert not np.any((a==0)&(b==2))
    assert np.all(next(neighborhood(p,c))[3]==-1)

def test_batch_and_invalid():
    p=np.arange(12).reshape(4,3)*.1;c=np.tile(np.eye(3),(4,1,1))
    def edges(batch):
        return sorted((int(a),int(b),float(q),int(r)) for block in neighborhood(p,c,batch=batch) for a,b,q,r in zip(*block))
    assert edges(1)==edges(10)
    with pytest.raises(ValueError): list(neighborhood(p,-c))
    assert list(neighborhood(p[:0],c[:0]))==[]

def test_lineage():
    ids=root_ids(3); a,b,n=child_ids(3,ids,[2,0,1]); assert a.tolist()==[3,4,5] and b.tolist()==[0,0,2] and n==6
    with pytest.raises(ValueError): child_ids(2,ids,[1,1,1])

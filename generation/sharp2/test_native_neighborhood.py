import numpy as np
import pytest
from native_neighborhood import NativeGrid,bhattacharyya

def pairs(g,**kw): return {(int(a),int(b),int(r)) for aa,bb,rr in g.edges(**kw) for a,b,r in zip(aa,bb,rr)}

def test_layout_and_boundaries():
    for layout in ('LHW','HWL'):
        g=NativeGrid.from_layout(24,(2,3,4),layout)
        expected={(i,j,int(a[0]!=b[0])) for i,a in enumerate(g.coordinates) for j,b in enumerate(g.coordinates) if i!=j and max(abs(a[1:]-b[1:]))<=1}
        assert pairs(g,batch=1)==pairs(g,batch=100)==expected
        assert pairs(g,cross_layer=False)=={e for e in expected if e[2]==0}

def test_sparse_reordered():
    g=NativeGrid(np.array([[1,0,0],[0,2,2],[0,0,0]]),(2,3,3))
    assert pairs(g,radius=0)=={(0,2,1),(2,0,1)}
    with pytest.raises(ValueError): NativeGrid(np.zeros((2,3),int),(2,3,3))

def test_affinity():
    p=np.array([[0.,0,0],[2.,0,0],[0.,0,0]]); c=np.array([np.eye(3),np.eye(3),np.eye(3)*4]); a=np.array([0,0,0]); b=np.array([0,1,2]); v=bhattacharyya(p,c,a,b)
    assert np.allclose(v,[1,np.exp(-.5),(.8)**1.5]); assert np.allclose(v,bhattacharyya(p*100,c*10000,b,a))
    with pytest.raises(np.linalg.LinAlgError): bhattacharyya(p,-c,a,b)

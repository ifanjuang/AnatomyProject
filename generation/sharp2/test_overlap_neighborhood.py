import numpy as np
from overlap_neighborhood import overlap_neighborhood

def test_elongated():
    p=np.array([[0,0,0],[0,.2,0],[0,.3,0],[5,0,0]])
    c=np.tile(np.eye(3)*.001,(4,1,1)); c[3,0,0]=9
    edges,_=next(overlap_neighborhood(p,c,k=1))
    assert (0,3) in set(zip(*edges[:2]))

def test_brute_force():
    rng=np.random.default_rng(42); p=rng.normal(size=(80,3)); a=rng.normal(size=(80,3,3)); c=a@a.transpose(0,2,1)+np.eye(3)*.01; c*=np.exp(rng.uniform(-5,5,80))[:,None,None]; l=np.arange(80)%2
    expected=set()
    for i in range(80):
        for layer in (0,1):
            b=np.flatnonzero((l==layer)&(np.arange(80)!=i)); d=p[b]-p[i]; q=np.einsum('ni,ni->n',d,np.linalg.solve(c[b]+c[i],d[...,None])[...,0]); order=np.lexsort((b,q)); expected.update((i,int(b[j])) for j in order[:5] if q[j]<=9)
    for batch in (1,17,100):
        actual=set()
        for e,t in overlap_neighborhood(p,c,layers=l,k=5,batch=batch): actual.update(zip(*e[:2]))
        assert actual==expected

def test_truncation_and_ties():
    p=np.zeros((5,3)); c=np.tile(np.eye(3),(5,1,1)); e,t=next(overlap_neighborhood(p,c,k=2)); assert t.all(); assert e[1][:2].tolist()==[1,2]

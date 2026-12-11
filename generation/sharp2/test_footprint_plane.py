import numpy as np
from footprint_plane import inspect_planar
from footprint_guard import inspect
K=np.array([[100,0,50],[0,100,50],[0,0,1.]])
p=np.array([[0.,0.,1.]])
c=np.array([np.eye(3)*.0025])

def test_steep_plane():
    d=np.broadcast_to(1/(1+.012*(np.arange(101)-50)),(101,101))
    assert inspect(p,c,d,K)[0][0]=='discontinuity'
    s,r=inspect_planar(p,c,d,K); assert s[0]=='continuous' and r[0]<1e-10

def test_step_and_hole():
    d=np.ones((101,101)); d[:,51:]=2
    assert inspect_planar(p,c,d,K)[0][0]=='discontinuity'
    d[50,50]=np.nan
    assert inspect_planar(p,c,d,K)[0][0]=='unsupported'

def test_budget_and_batch():
    d=np.ones((101,101)); pp=np.repeat(p,3,axis=0); cc=np.repeat(c,3,axis=0)
    assert inspect_planar(p,c,d,K,max_rings=1)[0][0]=='unsupported'
    assert np.array_equal(inspect_planar(pp,cc,d,K,batch=1)[0],inspect_planar(pp,cc,d,K,batch=3)[0])

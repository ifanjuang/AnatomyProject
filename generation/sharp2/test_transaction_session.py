import numpy as np
from transaction_session import TransactionSession,RasterEvaluator
from transaction_core import Rule

def test_isolation_and_cumulative(tmp_path):
    def render(s,c,o):
        return np.full((2,2,3),s['x'][0]),np.ones((2,2)),None
    e=RasterEvaluator(render,{}, {},np.ones((2,2,3)),np.ones((2,2),bool))
    a={'x':np.array([.5])}
    t=TransactionSession(a,e,{'mae':Rule('min',0,0)},report_path=tmp_path/'audit.json')
    def change(s,k):
        s['x']+=.1*k
        return s
    assert t.attempt(change,objective='mae',min_gain=.01)['status']=='accepted'
    assert t.attempt(lambda s,k:s,objective='mae',min_gain=.01)['status']=='rollback'
    assert a['x'][0]==.5
    b=t.snapshot(); b['x'][0]=0
    assert t.snapshot()['x'][0]==.6

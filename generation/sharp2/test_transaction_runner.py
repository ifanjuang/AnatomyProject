import numpy as np
from transaction_runner import run,contract_id
from transaction_core import Rule

def test_retry_and_rollback(tmp_path):
    ref=np.array([0.])
    rules={'error':Rule('min',.3,.3)}
    out,r=run(ref,lambda a,s:a+s,lambda a:{'error':float(a[0])},rules,contract='a',report_path=tmp_path/'report.json')
    assert out[0]==.25 and ref[0]==0 and len(r['attempts'])==3
    out,r=run(ref,lambda a,s:a+s,lambda a:{'error':float(a[0])}, {'error':Rule('min',0,0)},contract='a')
    assert out is ref and r['status']=='rollback'

def test_contract():
    a=np.zeros((2,2,3)); m=np.ones((2,2),bool)
    assert contract_id({}, {}, a,m)!=contract_id({}, {}, a,~m)

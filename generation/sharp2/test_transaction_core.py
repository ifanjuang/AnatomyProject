import pytest
from transaction_core import TransactionCore, Rule

def test_cumulative_and_stale():
    t=TransactionCore({'error':0.,'alpha':1.},{'error':Rule('min',.125,.125),'alpha':Rule('max',.125,.25)},contract_id='fixed')
    assert not t.commit({'error':.125,'alpha':.875},contract_id='fixed',revision=0)
    assert t.commit({'error':.25,'alpha':.875},contract_id='fixed',revision=1)==('error:cumulative',)
    assert t.revision==1 and t.current['error']==.125
    with pytest.raises(ValueError): t.commit({'error':0.,'alpha':1.},contract_id='fixed',revision=0)
    with pytest.raises(ValueError): t.evaluate({'error':float('nan'),'alpha':1.},contract_id='fixed',revision=1)
    with pytest.raises(TypeError): t.original['error']=2

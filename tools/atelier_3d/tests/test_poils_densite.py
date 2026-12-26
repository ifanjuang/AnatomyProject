"""Contrat de densité : sélection stable, globale et régionale."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tete'))
from poils_reglages import selection,valide


def test_densite_monotone_et_zones():
    a=np.zeros((4000,16),np.float32)
    a[:,11]=np.tile(np.arange(1000,dtype=np.float32)/1000,4)
    a[:,12]=np.repeat(np.arange(4),1000)
    r={'visage':.5,'bras':.25,'jambes':.15}
    q0=selection(a,{**r,'densite':0})
    q1=selection(a,r)
    q2=selection(a,{**r,'densite':2})
    assert not q0.any()
    assert np.all(q2[q1]) and q2.sum()>q1.sum()
    assert q2[:1000].all()
    np.testing.assert_array_equal(q2[1000:2000],q2[3000:])
    assert 250<q2[2000:3000].sum()<350
    assert not selection(a,{'visage':0,'bras':0,'jambes':0,'densite':2}).any()


def test_densite_bornes():
    assert valide({'densite':float('nan')})['densite']==1
    assert valide({'densite':-4})['densite']==0
    assert valide({'densite':9,'bras':3})['densite']==2
    assert valide({'bras':3})['bras']==1
    assert valide(None)['densite']==1

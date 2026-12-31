import numpy as np
import anny_closed as ac


def test_closed_volume_preserves_outer_indices_and_positive_elements(monkeypatch):
    body=dict(vertices=np.array([[0.,0,.1],[.04,0,.1],[.04,.04,.11],[0,.04,.1]]),
              faces=np.array([[0,1,2],[0,2,3]]),corner_uv=np.zeros((2,3,2)))
    monkeypatch.setattr(ac,'connected_patch',lambda *args:[0,1])
    x,t,pin,source=ac.volume(body,body,3,inner_fraction=.5)
    assert np.array_equal(x[:4],body['vertices'])
    assert ac.qualify_rest(x,t)['accepted']
    assert pin.sum()==4 and pin[-4:].all()
    r,ops=ac.diagnose(x,t,pin)
    assert min(r['frequency_hz'])>0
    assert np.isclose(r['mass_kg'],ac.DENSITY*ac.qualify_rest(x,t)['total_absolute_volume_m3'])


def test_relative_damping_and_unforced_energy():
    values=np.arange(1.,9.)**2
    ops=(None,None,np.ones(9),values,np.eye(9)[:,:8])
    rows={r['case']:r for r in ac.motion(ops)}
    assert rows['translation']['max_relative_mm']==0
    assert rows['release']['final_energy_j']<rows['release']['initial_energy_j']
    z=rows['zero_damping']
    assert abs(z['final_energy_j']/z['initial_energy_j']-1)<1e-6

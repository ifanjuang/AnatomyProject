import numpy as np
import torch
import pytest
from perspective_detail import crop_grid,regions,attribute
from test_perspective_audit import OrbitReference,scene
from perspective_audit import camera,raster_grid,render,compare,audit


def test_roi_preserves_rays():
    r=np.zeros((20,30),bool);r[5:8,7:9]=True;r[18,28]=True
    assert regions(r)[0]==dict(box=[5,7,8,9],pixels=6)
    assert crop_grid(r.shape,(40,60),[5,7,8,9],padding=1)==(8,12,18,20)
    assert crop_grid(r.shape,(40,60),[0,0,20,30],max_pixels=10) is None


def test_row_mass_under_oblique_camera():
    g=scene();p=g.mean_vectors.clone();p[0,0,0]+=.5
    b=g._replace(mean_vectors=p);v=camera(torch.tensor([0.,0.,2.]),30,0)
    hw,k=raster_grid(30.,(15,15));k=torch.tensor(k,dtype=torch.float32)
    backend=OrbitReference();seen=torch.ones(2,dtype=torch.bool)
    a=render(g,seen,v,k,hw,backend);c=render(b,seen,v,k,hw,backend)
    mask=(a['alpha']>.9)&(c['alpha']<.5)
    r,m=attribute(g,b,v,k,hw,mask,backend)
    assert r['status']=='diagnostic_only' and r['positive_mass_loss']>0
    assert r['net_mass_loss']==pytest.approx(float((a['alpha'][mask]-c['alpha'][mask]).sum()),rel=.002)
    assert r['changed_row_positive_mass_loss']>0
    assert m['changed'][m['row_id']==0].all()

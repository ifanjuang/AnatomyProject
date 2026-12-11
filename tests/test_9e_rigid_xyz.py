"""Rigid diagnostic regression on synthetic calibrated nonplanar geometry."""
import importlib.util
import sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

TOOLS=Path(__file__).resolve().parents[1]/'tools'/'9e'
sys.path.insert(0,str(TOOLS))
spec=importlib.util.spec_from_file_location('alignment_9e',TOOLS/'Sharp2-9E-pointmap-align.py')
align=importlib.util.module_from_spec(spec);spec.loader.exec_module(align)


def fixture():
    h,w=96,120;y,x=np.indices((h,w));K=np.array([[150.,0,59.5],[0,150.,47.5],[0,0,1.]])
    z=2+.15*np.sin(x/12)+.08*np.cos(y/9)
    p=np.stack(((x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z),axis=-1)
    return p,np.ones_like(z),z,K


def test_known_rigid_recovered():
    p,a,z,K=fixture();R=Rotation.from_euler('xyz',[7,-10,5],degrees=True).as_matrix();t=np.array([.1,-.04,.2]);q=(p-t)@R
    r=align.diagnose(q,a,z,K,rigid=True);c=r['rigid']
    assert c['status']=='diagnostic_complete' and c['holdout_projection_compatible']
    np.testing.assert_allclose(c['rotation'],R,atol=1e-7)
    np.testing.assert_allclose(c['translation_xyz_model_units'],t,atol=1e-7)
    assert c['heldout_reprojection_px']['p95']<1e-5
    assert c['heldout_reprojection_px']['p95']<r['translated']['heldout_reprojection_px']['p95']
    assert not c['metric_validated'] and not c['geometry_published']


def test_identity_and_legacy():
    p,a,z,K=fixture();r=align.diagnose(p,a,z,K,rigid=True)
    np.testing.assert_allclose(r['rigid']['rotation'],np.eye(3),atol=1e-7)
    assert r['rigid']['rotation_det']>0.999999
    assert 'rigid' not in align.diagnose(p,a,z,K)


def test_intrinsics_only_hypotheses():
    p,a,z,K=fixture(); y,x=np.indices(z.shape)
    true=K.copy();true[0,0]=240.;true[1,1]=225.;true[0,2]+=9;true[1,2]-=6
    q=np.stack(((x-true[0,2])*z/true[0,0],(y-true[1,2])*z/true[1,1],z),axis=-1)
    before=q.copy();r=align.diagnose(q,a,z,K,camera_hypotheses=True);c=r['camera_hypotheses'];best=c['independent_fx_fy_center']
    np.testing.assert_array_equal(q,before)
    np.testing.assert_allclose(best['intrinsics'],true,atol=1e-6)
    assert best['heldout_reprojection_px']['p95']<1e-5
    assert best['heldout_reprojection_px']['p95']<c['focal_only']['heldout_reprojection_px']['p95']
    assert best['holdout_projection_compatible'] and not best['auto_applied'] and not best['metric_validated']


def test_focal_only_preserves_principal_point():
    p,a,z,K=fixture();q=p.copy();q[...,:2]*=.5
    r=align.diagnose(q,a,z,K,camera_hypotheses=True)['camera_hypotheses']['focal_only']
    true=K.copy();true[0,0]*=2;true[1,1]*=2
    np.testing.assert_allclose(r['intrinsics'],true,atol=1e-6)
    assert r['heldout_reprojection_px']['p95']<1e-5

import numpy as np
import pytest
from source_adapters import moge3_prediction


def fixture(h=19,w=31):
    y,x=np.indices((h,w)); k=np.array([[.9,0,.43],[0,1.3,.57],[0,0,1.]])
    z=(2+.001*x*x+.02*y).astype(np.float32)
    p=np.stack((((x+.5)/w-k[0,2])/k[0,0]*z,((y+.5)/h-k[1,2])/k[1,1]*z,z),-1).astype(np.float32)
    mask=np.ones((h,w),bool);mask[0,0]=False;z[0,0]=np.inf;p[0,0]=np.inf
    return dict(depth=z,points=p,mask=mask,intrinsics=k)


def adapt(p,**kw):
    args=dict(model_id='metric-test',model_revision='fixture',metric_checkpoint=True)
    args.update(kw)
    return moge3_prediction(p,p['depth'].shape,**args)


def test_normalized_intrinsics_mask_and_metric():
    p=fixture();z,k,m,r=adapt(p,chunk=13)
    np.testing.assert_allclose(k,[[31*.9,0,31*.43-.5],[0,19*1.3,19*.57-.5],[0,0,1.]])
    np.testing.assert_array_equal(z[m],p['depth'][m]);assert np.isnan(z[0,0]);assert np.isinf(p['depth'][0,0])
    assert r['verified_pixels']==m.sum() and r['max_reprojection_px']<1e-4
    assert not r['reference_camera_applied'] and not r['metric_validated'] and not r['mask_is_confidence']


def test_torch_native_mask():
    torch=pytest.importorskip('torch');p=fixture()
    a=adapt(p);b=adapt({k:torch.from_numpy(v) for k,v in p.items()})
    for x,y in zip(a[:3],b[:3]):np.testing.assert_allclose(x,y,equal_nan=True)


@pytest.mark.parametrize('bad,match', [('pixel_K','reprojection'),('off_axis','reprojection'),('depth_twice','Z mismatch'),('nonfinite','Invalid depth'),('float_mask','boolean mask'),('empty','No valid'),('wrong_shape','unbatched')])
def test_reject_bad_native_contract(bad,match):
    p=fixture()
    if bad=='pixel_K':p['intrinsics']=np.diag([31,19,1])@p['intrinsics']
    if bad=='off_axis':p['points'][-1,-1,0]+=.5
    if bad=='depth_twice':p['depth'][2,3]*=2
    if bad=='nonfinite':p['points'][2,3,1]=np.inf
    if bad=='float_mask':p['mask']=p['mask'].astype(np.float32)
    if bad=='empty':p['mask'][:]=False
    if bad=='wrong_shape':p['points']=p['points'][None]
    with pytest.raises(ValueError,match=match):adapt(p,chunk=13)


def test_explicit_metric_attestation():
    with pytest.raises(ValueError,match='attestation'):adapt(fixture(),metric_checkpoint=False)
    with pytest.raises(ValueError,match='identity'):adapt(fixture(),model_revision='')


def test_resolution_and_refinement_camera_not_reused():
    p=fixture(17,29);r=adapt(p)
    q=fixture(21,37);s=adapt(q)
    assert r[1][0,0]!=s[1][0,0]
    q['intrinsics']=np.diag([29/37,17/21,1])@q['intrinsics']
    with pytest.raises(ValueError,match='reprojection'):adapt(q)

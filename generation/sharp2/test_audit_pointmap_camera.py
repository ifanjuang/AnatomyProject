import numpy as np
import pytest
from PIL import Image
from camera_contract import intrinsics
from metric_integrity import digest
from audit_pointmap_camera import audit


def test_implicit_camera_diagnostic_without_admission(tmp_path):
    im=tmp_path/'rgb.png';raw=tmp_path/'pointmap.npz';h,w=64,80
    Image.new('RGB',(w,h)).save(im)
    k=intrinsics(100,(h,w)); y,x=np.indices((h,w));z=2+.01*x
    points=np.stack(((x-k[0,2])*z/k[0,0],(y-k[1,2])*z/k[1,1],z),axis=-1).astype(np.float32)
    np.savez(raw,points=points*4,alpha=np.ones((h,w),np.float32),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),convention='sapiens2_hf_xyz_explicit',pointmap_stage='canonical',predicted_scale=4.,model_id='test',model_revision='test',image_sha256=digest(im))
    r=audit(raw,im,65.)
    assert not r['reprojection']['accepted'] and not r['geometry_published']
    fit=r['reprojection']['implicit_camera'];assert fit['status']=='diagnostic_fit'
    np.testing.assert_allclose(fit['intrinsics'],k,atol=.001)
    assert fit['candidate_holdout']['p95_px']<.001 and not r['auto_applied']
    Image.new('RGB',(w,h),'white').save(im)
    with pytest.raises(ValueError,match='digest'):audit(raw,im,65.)
